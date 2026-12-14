"""Project-local Windows PostgreSQL and n8n services. Run from the repository root."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "data/.demo/stack"
PG = ROOT / "work/pg-runtime/node_modules/@embedded-postgres/windows-x64/native/bin"
CLUSTER = PRIVATE / "pgdata"
PORT = 55432
HOST = "127.0.0.1"
N8N = ROOT / "work/n8n-local/node_modules/n8n/bin/n8n"


def credentials():
    PRIVATE.mkdir(parents=True, exist_ok=True)
    path = PRIVATE / "local.json"
    if not path.exists():
        if CLUSTER.exists():
            raise RuntimeError("Restore the local credentials before restarting this cluster.")
        with path.open("x", encoding="utf-8") as out:
            json.dump({name: secrets.token_urlsafe(40) for name in ("admin", "app", "automation", "encryption", "n8n")}, out)
    return json.loads(path.read_text(encoding="utf-8"))


def admin():
    return psycopg.connect(host=HOST, port=PORT, user="sg_admin", password=credentials()["admin"],
                           dbname="postgres", autocommit=True, connect_timeout=5)


def ensure_pg():
    keys = credentials()
    if not (CLUSTER / "PG_VERSION").exists():
        with tempfile.TemporaryDirectory(dir=PRIVATE) as tmp:
            pw = Path(tmp) / "bootstrap"
            pw.write_text(keys["admin"] + "\n", encoding="ascii")
            subprocess.run([PG / "initdb.exe", "-U", "sg_admin", "-D", CLUSTER, "--no-locale",
                            "-E", "UTF8", "-A", "scram-sha-256", "--pwfile", pw], check=True)
    ctl = [PG / "pg_ctl.exe", "-D", CLUSTER]
    if subprocess.run([*ctl, "status"], stdout=subprocess.DEVNULL).returncode:
        subprocess.run([*ctl, "-l", PRIVATE / "postgres.log", "-o", f"-h {HOST} -p {PORT} -c timezone=UTC",
                        "-w", "start"], check=True, stdin=subprocess.DEVNULL)
    with admin() as conn:
        if Path(conn.execute("show data_directory").fetchone()[0]).resolve() != CLUSTER.resolve():
            raise RuntimeError("Unexpected PostgreSQL data directory.")
        if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname='sg_app'").fetchone():
            conn.execute(sql.SQL("CREATE ROLE sg_app LOGIN PASSWORD {}").format(sql.Literal(keys["app"])))
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname='supplyguard'").fetchone():
            conn.execute("CREATE DATABASE supplyguard OWNER sg_app")
        print("PostgreSQL", conn.execute("show server_version").fetchone()[0], "on", HOST, PORT)


def api_env(database="supplyguard"):
    keys = credentials()
    url = f"postgresql+psycopg://sg_app:{keys['app']}@{HOST}:{PORT}/{database}"
    return dict(os.environ, DATABASE_URL=url, SUPPLYGUARD_AUTOMATION_TOKEN=keys["automation"])


def migrate(database="supplyguard"):
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], env=api_env(database), cwd=ROOT, check=True)


if __name__ == "__main__":
    ensure_pg()
    migrate()
