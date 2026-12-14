"""Bounded local extraction, BM25 passage ranking and cited Groq answers."""
from collections import Counter
from io import BytesIO
import json
from math import log
import re
from zipfile import ZipFile

from docx import Document
from docx.table import Table
from fastapi import HTTPException
from pypdf import PdfReader
from sqlalchemy import select

from backend.llm import groq
from backend.models import SourceDocument


STOP = set("a an and are as at be by can do does for from how i in is it of on or our should the to we what when which who with".split())
DELIVERY = "delivery shipment delay late overdue schedule warehouse notification receipt escalation"
PURCHASING = "procurement purchase approval quantity pricing price discount negotiation quotation delivery terms"


def tokens(text):
    return [word for word in re.findall(r"[^\W_]+", text.casefold()) if word not in STOP]


def pages(raw, extension):
    if extension == "pdf":
        pdf = PdfReader(BytesIO(raw))
        if pdf.is_encrypted or len(pdf.pages) > 200:
            raise ValueError
        for number, page in enumerate(pdf.pages, 1):
            yield number, page.extract_text()
    elif extension == "docx":
        with ZipFile(BytesIO(raw)) as archive:
            if sum(info.file_size for info in archive.infolist()) > 16_000_000:
                raise ValueError
        lines = []
        for block in Document(BytesIO(raw)).iter_inner_content():
            if isinstance(block, Table):
                lines.extend(" | ".join(cell.text for cell in row.cells) for row in block.rows)
            else:
                lines.append(block.text)
        yield None, "\n".join(lines)
    else:
        yield None, raw.decode("utf-8-sig")


def extract(raw, extension):
    chunks = []
    length = 0
    try:
        for page, content in pages(raw, extension):
            text = " ".join(content.split())
            length += len(text)
            if length > 400_000 or "\x00" in text:
                raise ValueError
            start = 0
            while start < len(text):
                end = min(start + 900, len(text))
                if end < len(text):
                    boundary = text.rfind(" ", start + 600, end)
                    if boundary > start:
                        end = boundary
                passage = text[start:end]
                counts = Counter(tokens(passage))
                if counts:
                    chunks.append(dict(page=page, text=passage, terms=dict(counts)))
                if end == len(text):
                    break
                start = end - 120
    except Exception:
        raise HTTPException(422, "Cannot read this file. Use an unlocked text PDF, DOCX or UTF-8 text within limits.") from None
    if not chunks:
        raise HTTPException(422, "No searchable text found. Scanned pages require OCR first.")
    return chunks


def library(db):
    return db.execute(select(SourceDocument.id, SourceDocument.kind, SourceDocument.title,
                             SourceDocument.supplier_id, SourceDocument.synthetic,
                             SourceDocument.allow_groq, SourceDocument.chunks)
                      .where(SourceDocument.active).order_by(SourceDocument.id)).all()


def retrieve(documents, query, supplier_id, synthetic, kind=None):
    words = set(tokens(query))
    pool = []
    frequency = Counter()
    total = 0
    for doc in documents:
        if doc.synthetic != synthetic or doc.supplier_id not in (None, supplier_id) or (kind and kind != doc.kind):
            continue
        for number, chunk in enumerate(doc.chunks, 1):
            size = sum(chunk["terms"].values())
            total += size
            matches = words.intersection(chunk["terms"])
            frequency.update(matches)
            pool.append((doc, number, chunk, size, matches))
    if not pool:
        return []
    mean = total / len(pool)
    ranked = []
    for doc, number, chunk, size, matches in pool:
        if not matches:
            continue
        score = 0
        for word in sorted(matches):
            count = chunk["terms"][word]
            weight = log(1 + (len(pool) - frequency[word] + .5) / (frequency[word] + .5))
            score += weight * (2.2 * count) / (count + 1.2 * (.25 + .75 * size / mean))
        ranked.append((score, dict(id=doc.id, title=doc.title, kind=doc.kind, passage=number,
                                   page=chunk["page"], text=chunk["text"], allow_groq=doc.allow_groq)))
    results = []
    counts = Counter()
    for _, source in sorted(ranked, key=lambda pair: -pair[0]):
        if counts[source["id"]] < 2:
            results.append(source)
            counts[source["id"]] += 1
        if len(results) == 5:
            break
    return results


def context(sources):
    passages = {f"S{i}": source["text"] for i, source in enumerate(sources, 1) if source["allow_groq"]}
    return {"passages": passages} if passages else {}


def answer(settings, question, sources):
    facts = context(sources)
    if not facts:
        return None
    prompt = (
        "Answer the question only from the supplied passages. Return only a JSON object "
        'like {"answer":"Short answer","citations":["S1"]}. Include every supporting source ID. '
        "If evidence is insufficient return {}. Preserve exact numbers, dates and exceptions. "
        "Do not claim approval or give legal advice."
    )
    raw = groq.generate(settings, prompt, dict(question=question, **facts))
    if not raw:
        return None
    try:
        data = json.loads(raw)
        text, refs = data["answer"], data["citations"]
        if not isinstance(text, str) or not text.strip() or len(text) > 1500:
            return None
        if not isinstance(refs, list) or not refs or not all(r in facts["passages"] for r in refs):
            return None
        support = " ".join(facts["passages"][r] for r in refs)
        if not set(re.findall(r"\d+(?:\.\d+)?", text)) <= set(re.findall(r"\d+(?:\.\d+)?", support)):
            return None
        return dict(answer=text, citations=list(dict.fromkeys(refs)))
    except (TypeError, ValueError, KeyError):
        return None
