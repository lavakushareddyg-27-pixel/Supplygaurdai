import hashlib
from io import BytesIO
import json
from urllib.error import URLError

import pytest

from backend.ml import download_data
from backend.ml.profile_scms import inspect_csv


# Small byte fixtures exercise the transport only. The separate snapshot test reads the genuine CSV.
PAYLOAD = b"column_a,column_b\r1,2\r"
FIXTURE = {
    "mirror_url": "https://example.test/fixture.csv",
    "bytes": len(PAYLOAD),
    "sha256": hashlib.sha256(PAYLOAD).hexdigest(),
}


def test_download_keeps_original_bytes_and_reuses_verified_file(tmp_path, monkeypatch):
    calls = []

    def response(request, timeout):
        calls.append(request.full_url)
        return BytesIO(PAYLOAD)

    monkeypatch.setattr(download_data, "urlopen", response)
    path = tmp_path / "raw" / "fixture.csv"
    assert download_data.acquire(path, FIXTURE) == "Downloaded and verified"
    assert path.read_bytes() == PAYLOAD
    assert download_data.acquire(path, FIXTURE) == "Already verified"
    assert calls == [FIXTURE["mirror_url"]]
    assert list(path.parent.iterdir()) == [path]


@pytest.mark.parametrize("response_bytes", [PAYLOAD[:-1], PAYLOAD + b"extra", PAYLOAD.replace(b"1", b"3")])
def test_bad_payload_never_becomes_raw_file(tmp_path, monkeypatch, response_bytes):
    monkeypatch.setattr(download_data, "urlopen", lambda *a, **k: BytesIO(response_bytes))
    path = tmp_path / "fixture.csv"
    with pytest.raises(download_data.IntegrityError):
        download_data.acquire(path, FIXTURE)
    assert list(tmp_path.iterdir()) == []


def test_existing_mismatch_is_preserved(tmp_path):
    path = tmp_path / "fixture.csv"
    path.write_bytes(b"operator file")
    with pytest.raises(download_data.IntegrityError, match="SHA-256 mismatch"):
        download_data.acquire(path, FIXTURE)
    assert path.read_bytes() == b"operator file"


def test_unavailable_mirror_creates_no_csv(tmp_path, monkeypatch):
    def offline(*args, **kwargs):
        raise URLError("offline fixture")

    monkeypatch.setattr(download_data, "urlopen", offline)
    with pytest.raises(URLError):
        download_data.acquire(tmp_path / "fixture.csv", FIXTURE)
    assert list(tmp_path.iterdir()) == []


def test_genuine_snapshot_integrity_and_fields():
    source = download_data.metadata()
    path = download_data.ROOT / source["local_path"]
    if not path.is_file():
        pytest.skip("Run python -m backend.ml.download_data to acquire the ignored SCMS CSV.")
    raw = path.read_bytes()
    git_header = f"blob {len(raw)}\0".encode()
    assert hashlib.sha1(git_header + raw, usedforsecurity=False).hexdigest() == source["mirror_git_blob_sha1"]
    assert raw.startswith(b"\xef\xbb\xbf") and b"\n" not in raw
    result = inspect_csv(path, source)
    stored = download_data.ROOT / "docs" / "scms_profile.json"
    assert result == json.loads(stored.read_text(encoding="utf-8"))
    assert (result["rows"], result["columns"]) == (10_324, 33)
    fields = result["fields"]
    assert fields["Vendor"]["distinct_nonblank"] == 73
    assert fields["PO / SO #"]["distinct_nonblank"] == 6233
    for field in ("Vendor", "PO / SO #", "Scheduled Delivery Date", "Delivered to Client Date"):
        assert fields[field]["blank"] == 0
    assert result["delivery_comparison"]["paired"] == 10_324
    assert fields["Scheduled Delivery Date"]["invalid_dates"] == fields["Delivered to Client Date"]["invalid_dates"] == 0
