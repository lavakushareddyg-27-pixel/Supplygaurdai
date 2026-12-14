"""Run the local PostgreSQL application and n8n scheduler as one supervised stack."""
import os
import socket
import subprocess
import sys
import time
from urllib.request import urlopen

from automation.local_stack import ROOT, PRIVATE, N8N, HOST, api_env, ensure_pg, migrate
from automation.n8n_local import environment


def check(url, process):
    for _ in range(180):
        if process.poll() is not None:
            raise RuntimeError(f"Service exited before {url} became ready")
        try:
            with urlopen(url, timeout=3) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(.5)
    raise TimeoutError(url)


def main():
    if not (PRIVATE / "ready").is_file():
        raise SystemExit("Complete the PostgreSQL import and n8n provisioning first.")
    for port in (8002, 3000, 5678):
        with socket.socket() as sock:
            sock.bind((HOST, port))
    ensure_pg()
    migrate()
    public = {k: v for k, v in os.environ.items() if not k.startswith(("GROQ_", "SUPPLYGUARD_", "DATABASE_URL"))}
    public["NEXT_PUBLIC_API_BASE_URL"] = "http://127.0.0.1:8002"
    processes = []
    try:
        def start(command, folder, env, check_url):
            process = subprocess.Popen(command, cwd=folder, env=env)
            processes.append(process)
            check(check_url, process)

        start([sys.executable, "-m", "uvicorn", "backend.main:app", "--host", HOST, "--port", "8002"],
              ROOT, api_env(), "http://127.0.0.1:8002/api/v1/health")
        start(["node.exe", "node_modules/next/dist/bin/next", "start", "--hostname", HOST, "--port", "3000"],
              ROOT / "frontend", public, "http://127.0.0.1:3000/login")
        start(["node.exe", N8N, "start"], PRIVATE, environment(), "http://127.0.0.1:5678/healthz")
        print("SupplyGuard http://127.0.0.1:3000/login | n8n http://127.0.0.1:5678", flush=True)
        while all(process.poll() is None for process in processes):
            time.sleep(2)
        raise RuntimeError("A service stopped. Review the server logs.")
    except KeyboardInterrupt:
        pass
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=20)


if __name__ == "__main__":
    main()
