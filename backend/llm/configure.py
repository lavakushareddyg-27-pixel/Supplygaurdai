"""Verify a local key before saving it in the ignored project environment file."""
from dataclasses import replace
from getpass import getpass
import os
import sys

from dotenv import set_key

from backend.config import LOCAL_ENV, Settings
from backend.llm.groq import probe


def main():
    if os.getenv("SUPPLYGUARD_ENV", "local").strip().lower() != "local":
        raise SystemExit("Use the deployment secret manager in production.")
    if not sys.stdin.isatty():
        raise SystemExit("Use an interactive terminal for masked input.")
    if LOCAL_ENV.is_symlink():
        raise SystemExit("Expected a regular project .env file.")
    key = getpass("Groq API key (hidden): ").strip()
    if not key or not key.isascii() or not key.isprintable() or any(c.isspace() for c in key):
        raise SystemExit("Expected a single key without spaces.")
    settings = replace(Settings.from_environment(), groq_api_key=key)
    status = probe(settings)
    if status != "connected":
        raise SystemExit(f"Groq check failed ({status}). The local file was not changed.")
    set_key(str(LOCAL_ENV), "GROQ_API_KEY", key, encoding="utf-8-sig")
    print("Groq verified. Key saved in the project .env file.")
    if "GROQ_API_KEY" in os.environ or os.getenv("SUPPLYGUARD_LOCAL_ONLY") == "1":
        print("A process override is active. Restart without it to use the file.")


if __name__ == "__main__":
    main()
