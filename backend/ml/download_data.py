"""Acquire and verify the pinned SCMS delivery-history CSV without modifying its bytes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from urllib.error import URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[2]
METADATA = ROOT / "docs" / "scms_metadata.json"
CHUNK_SIZE = 64 * 1024


class IntegrityError(ValueError):
    """The file does not match the pinned dataset."""


def metadata():
    return json.loads(METADATA.read_text(encoding="utf-8"))


def verify(path, source):
    with path.open("rb") as file:
        size = os.fstat(file.fileno()).st_size
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    if size != source["bytes"] or digest != source["sha256"]:
        raise IntegrityError(f"{path}: size or SHA-256 mismatch. Expected {source['bytes']} bytes and "
                             f"{source['sha256']}, got {size} bytes and {digest}.")
    return digest


def acquire(path, source):
    if path.exists():
        verify(path, source)
        return "Already verified"

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        request = Request(source["mirror_url"], headers={"User-Agent": "SupplyGuard-AI/SCMS-acquisition"})
        with urlopen(request, timeout=30) as response, NamedTemporaryFile(
            dir=path.parent, prefix=".scms-", suffix=".part", delete=False
        ) as file:
            temporary = Path(file.name)
            received = 0
            for chunk in iter(lambda: response.read(CHUNK_SIZE), b""):
                received += len(chunk)
                if received > source["bytes"]:
                    raise IntegrityError("The response exceeds the expected CSV size.")
                file.write(chunk)

        verify(temporary, source)
        try:
            # Windows rename refuses an existing destination. POSIX rename replaces it.
            if os.name == "nt":
                temporary.rename(path)
            else:
                os.link(temporary, path)
        except FileExistsError:
            verify(path, source)
            return "Already verified"
        return "Downloaded and verified"
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true", help="Check the local file without contacting the mirror.")
    args = parser.parse_args()
    try:
        source = metadata()
        path = ROOT / source["local_path"]
        if args.verify_only:
            verify(path, source)
            action = "Verified"
        else:
            action = acquire(path, source)
    except (OSError, URLError, ValueError) as error:
        print(f"SCMS acquisition failed: {error}", file=sys.stderr)
        return 1
    print(f"{action} {path} ({source['bytes']} bytes, SHA-256 {source['sha256']}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
