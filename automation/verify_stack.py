"""Run the browser demo against an isolated PostgreSQL database with live integrations."""
from datetime import UTC, datetime
import os
import secrets
import socket
import subprocess
import sys
import time
from urllib.request import urlopen

from psycopg import sql
from sqlalchemy import insert

from automation.local_stack import ROOT, admin, api_env, migrate
from backend.auth.security import hash_password
from backend.database import create_database_engine
from backend.models import Role, Supplier, SupplierProduct, SupplierQuotation, User
from backend.seed import seed_database


def prepare_fixture(url, password):
    engine = create_database_engine(url)
    try:
        seed_database(engine)
        with engine.begin() as conn:
            conn.execute(insert(User).values(display_name="Demo manager", role=Role.PROCUREMENT_MANAGER,
                         email="demo.procurement_manager@example.com", password_hash=hash_password(password)))
            for name, cap, days, price in [("Atlas", 20, 6, 10), ("River", 15, 4, 12), ("Express", 25, 2, 13)]:
                supplier = conn.scalar(insert(Supplier).values(code=name, name="Synthetic " + name,
                                       capacity=cap, is_synthetic=True).returning(Supplier.id))
                mapping = conn.scalar(insert(SupplierProduct).values(supplier_id=supplier, product_id=1,
                                      supplier_sku=name, capacity=cap, lead_time_days=days,
                                      is_synthetic=True).returning(SupplierProduct.id))
                conn.execute(insert(SupplierQuotation).values(supplier_product_id=mapping, quote_number="Q-" + name,
                             quoted_on=datetime.now(UTC).date(), currency="USD", unit_price=price,
                             minimum_quantity=1, is_synthetic=True))
    finally:
        engine.dispose()


def ready(url, process):
    for _ in range(120):
        if process.poll() is not None:
            raise RuntimeError("Test service exited")
        try:
            with urlopen(url, timeout=3) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(.5)
    raise TimeoutError(url)


def main():
    for port in (8002, 3001, 5678):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", port))
    database = "sg_check_" + secrets.token_hex(10)
    password = secrets.token_urlsafe(32)
    env = api_env(database)
    processes = []
    with admin() as conn:
        conn.execute(sql.SQL("CREATE DATABASE {} OWNER sg_app").format(sql.Identifier(database)))
    try:
        migrate(database)
        prepare_fixture(env["DATABASE_URL"], password)
        processes.append(subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.main:app",
                         "--host", "127.0.0.1", "--port", "8002"], env=env, cwd=ROOT))
        ready("http://127.0.0.1:8002/api/v1/health", processes[-1])
        public = {k: v for k, v in os.environ.items() if not k.startswith(("GROQ_", "SUPPLYGUARD_", "DATABASE_URL"))}
        public["NEXT_PUBLIC_API_BASE_URL"] = "http://127.0.0.1:8002"
        processes.append(subprocess.Popen(["node.exe", "node_modules/next/dist/bin/next", "start", "--hostname",
                         "127.0.0.1", "--port", "3001"], env=public, cwd=ROOT / "frontend"))
        ready("http://127.0.0.1:3001/login", processes[-1])
        subprocess.run(["node.exe", "tests/live-stack.cjs"], cwd=ROOT, check=True,
                       env=dict(public, TEST_LOGIN=password, SG_PYTHON=sys.executable))
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=15)
        with admin() as conn:
            conn.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database)))


if __name__ == "__main__":
    main()
