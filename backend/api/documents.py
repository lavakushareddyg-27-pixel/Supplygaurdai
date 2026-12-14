import base64
from hashlib import sha256
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Request
from pydantic import Field
from sqlalchemy import select

from backend.api.disruptions import Manager
from backend.auth.routes import Database, check_origin
from backend.models import SourceDocument, Supplier
from backend.rag import retrieval
from backend.schemas.catalog import Input, Name, Quantity
from backend.services.disruptions import fingerprint
from backend.services.inventory import atomic


router = APIRouter(prefix="/api/v1/documents", tags=["Documents"], dependencies=[Depends(check_origin)])
Kind = Literal["contract", "policy", "agreement"]


class Upload(Input):
    title: Name
    kind: Kind
    supplier_id: Quantity | None = None
    synthetic: bool
    allow_groq: bool = False
    extension: Literal["pdf", "docx", "txt", "md"]
    content: str = Field(min_length=1, max_length=4_194_304)


class Question(Input):
    question: str = Field(min_length=2, max_length=500)
    supplier_id: Quantity | None = None
    synthetic: bool
    kind: Kind | None = None
    use_groq: bool = False


def check_scope(db, body):
    if body.supplier_id is not None:
        supplier = db.get(Supplier, body.supplier_id)
        if not supplier or not supplier.is_active or supplier.is_synthetic != body.synthetic:
            raise HTTPException(422, "Select an active supplier matching the data source.")


@router.get("")
def index(db: Database, user: Manager):
    documents = db.scalars(select(SourceDocument).where(SourceDocument.active).order_by(SourceDocument.id.desc()))
    suppliers = db.scalars(select(Supplier).where(Supplier.is_active).order_by(Supplier.name))
    return dict(documents=[dict(id=d.id, title=d.title, kind=d.kind, supplier_id=d.supplier_id,
                                synthetic=d.synthetic, allow_groq=d.allow_groq, chunk_count=d.chunk_count,
                                digest=d.digest, created_at=d.created_at) for d in documents],
                suppliers=[dict(id=s.id, name=s.name, synthetic=s.is_synthetic) for s in suppliers])


@router.post("", status_code=201)
def upload(body: Upload, db: Database, user: Manager):
    if body.kind != "policy" and not body.supplier_id:
        raise HTTPException(422, "Select the supplier for this contract or agreement.")
    check_scope(db, body)
    try:
        raw = base64.b64decode(body.content, validate=True)
    except ValueError:
        raise HTTPException(422, "Invalid file encoding.") from None
    digest = sha256(raw).hexdigest()
    key = fingerprint([body.kind, body.supplier_id, body.synthetic, digest])
    chunks = retrieval.extract(raw, body.extension)
    with atomic(db, "This file is already indexed in the selected scope.", "Library changed. Refresh and retry."):
        doc = SourceDocument(title=body.title, kind=body.kind, supplier_id=body.supplier_id,
                             synthetic=body.synthetic, allow_groq=body.allow_groq, digest=digest,
                             active_key=key, chunks=chunks, chunk_count=len(chunks), uploaded_by=user.id)
        db.add(doc)
    return {"id": doc.id, "chunk_count": doc.chunk_count}


@router.delete("/{document_id}", status_code=204)
def archive(document_id: Annotated[int, Path(gt=0, le=2147483647)], db: Database, user: Manager):
    with atomic(db, conflict_message="Library changed. Refresh and retry."):
        doc = db.get(SourceDocument, document_id)
        if not doc:
            raise HTTPException(404, "Document not found.")
        doc.active = False
        doc.active_key = None


@router.post("/ask")
def ask(body: Question, request: Request, db: Database, user: Manager):
    check_scope(db, body)
    sources = retrieval.retrieve(retrieval.library(db), body.question, body.supplier_id, body.synthetic, body.kind)
    db.close()
    result = retrieval.answer(request.app.state.settings, body.question, sources) if body.use_groq else None
    return dict(sources=sources, provider="Groq" if result else "Local search",
                **(result or {"answer": None, "citations": []}))
