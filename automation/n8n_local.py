"""Provision the two project workflows on an isolated local n8n instance."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

from psycopg import sql

from automation.local_stack import ROOT, PRIVATE, N8N, HOST, PORT, admin, credentials

WORKFLOWS = {"intake": "SGLocalIntake001", "notify": "SGLocalNotify001"}
CREDENTIAL = {"id": "SGJobsCredential", "name": "SupplyGuard internal jobs"}


def prepare():
    with admin() as conn:
        if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname='sg_n8n'").fetchone():
            conn.execute(sql.SQL("CREATE ROLE sg_n8n LOGIN PASSWORD {}").format(
                sql.Literal(credentials()["n8n"])))
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname='sg_n8n'").fetchone():
            conn.execute("CREATE DATABASE sg_n8n OWNER sg_n8n")
        conn.execute("REVOKE CONNECT ON DATABASE supplyguard FROM PUBLIC")
        conn.execute("REVOKE CONNECT ON DATABASE sg_n8n FROM PUBLIC")


def environment():
    keys = credentials()
    owner = PRIVATE / "n8n-owner.txt"
    if not owner.exists():
        import secrets
        with owner.open("x", encoding="utf8") as out:
            out.write(secrets.token_urlsafe(32) + "7aA!")
    password_hash = subprocess.check_output(
        ["node.exe", "-e", "process.stdout.write(require('bcryptjs').hashSync(require('fs').readFileSync(0,'utf8'),12))"],
        input=owner.read_bytes(), cwd=ROOT / "work/n8n-local").decode()
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("GROQ_", "SUPPLYGUARD_", "N8N_", "DB_")) and k != "DATABASE_URL"}
    env.update(N8N_USER_FOLDER=str(PRIVATE / "n8n"), N8N_ENCRYPTION_KEY=keys["encryption"],
               N8N_LISTEN_ADDRESS=HOST, N8N_HOST=HOST, N8N_PORT="5678", N8N_PROTOCOL="http",
               N8N_DIAGNOSTICS_ENABLED="false", N8N_VERSION_NOTIFICATIONS_ENABLED="false",
               N8N_TEMPLATES_ENABLED="false", N8N_PERSONALIZATION_ENABLED="false",
               N8N_INSTANCE_OWNER_MANAGED_BY_ENV="true", N8N_INSTANCE_OWNER_EMAIL="owner@supplyguard.example.com",
               N8N_INSTANCE_OWNER_FIRST_NAME="SupplyGuard", N8N_INSTANCE_OWNER_LAST_NAME="Local",
               N8N_INSTANCE_OWNER_PASSWORD_HASH=password_hash,
               N8N_BLOCK_ENV_ACCESS_IN_NODE="true", N8N_COMMUNITY_PACKAGES_ENABLED="false",
               N8N_PYTHON_ENABLED="false",
               DB_TYPE="postgresdb", DB_POSTGRESDB_HOST=HOST, DB_POSTGRESDB_PORT=str(PORT),
               DB_POSTGRESDB_DATABASE="sg_n8n", DB_POSTGRESDB_USER="sg_n8n",
               DB_POSTGRESDB_PASSWORD=keys["n8n"], GENERIC_TIMEZONE="Asia/Kolkata",
               N8N_RUNNERS_BROKER_LISTEN_ADDRESS=HOST, N8N_LOG_LEVEL="warn",
               EXECUTIONS_DATA_MAX_AGE="168")
    return env


def run(*args):
    env = environment()
    if args[0] == "execute":
        env["N8N_LOG_LEVEL"] = "info"
    subprocess.run(["node.exe", N8N, *args], cwd=PRIVATE, env=env, check=True)


def install():
    prepare()
    with tempfile.TemporaryDirectory(dir=PRIVATE) as temp:
        folder = Path(temp)
        auth = folder / "header.json"
        auth.write_text(json.dumps([{**CREDENTIAL, "type": "httpHeaderAuth", "data": {
            "name": "Authorization", "value": "Bearer " + credentials()["automation"]}}]), encoding="utf8")
        run("import:credentials", "--input=" + str(auth))
        auth.unlink()
        workflows = []
        for job, workflow_id in WORKFLOWS.items():
            workflow = json.loads((ROOT / "automation" / (job + ".json")).read_text(encoding="utf8"))
            workflow["id"] = workflow_id
            workflow["nodes"][1]["credentials"] = {"httpHeaderAuth": CREDENTIAL}
            workflows.append(workflow)
        path = folder / "workflows.json"
        path.write_text(json.dumps(workflows), encoding="utf8")
        run("import:workflow", "--input=" + str(path))
    for workflow_id in WORKFLOWS.values():
        run("publish:workflow", "--id=" + workflow_id)
    (PRIVATE / "ready").write_text("PostgreSQL and n8n provisioned\n", encoding="utf8")


if __name__ == "__main__":
    install()
