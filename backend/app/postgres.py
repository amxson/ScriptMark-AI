"""A private PostgreSQL 16 server for one computer: created, started and reached automatically.

The binaries come from database/package.json. Nothing is installed system-wide, the server listens on
127.0.0.1 only, and its random password is kept in the untracked file db.env.
"""
import hashlib
import os
import secrets
import subprocess
import tempfile
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[2]
BIN = ROOT / "database" / "node_modules" / "@embedded-postgres" / "windows-x64" / "native" / "bin"
CLUSTER = ROOT / "pgdata"
SECRET = ROOT / "db.env"
PORT = int(os.environ.get("SCRIPTMARK_PG_PORT", "5433"))
USER = "scriptmark"


def _password() -> str:
    if not SECRET.is_file():
        SECRET.write_text(f"SCRIPTMARK_PG_PASSWORD={secrets.token_urlsafe(24)}\n", encoding="utf-8")
    return SECRET.read_text(encoding="utf-8").strip().split("=", 1)[1]


def _run(tool: str, *args: str):
    exe = BIN / f"{tool}.exe"
    if not exe.is_file():
        raise RuntimeError("PostgreSQL is missing. Run start.ps1, or: npm ci --prefix database")
    # To a file, not a pipe: the server inherits the handle and a pipe would never close.
    with tempfile.TemporaryFile() as out:
        done = subprocess.run([str(exe), *args], stdin=subprocess.DEVNULL, stdout=out, stderr=out)
        out.seek(0)
        return done.returncode, out.read().decode("utf-8", "replace")


def _connect(database: str):
    return psycopg.connect(host="127.0.0.1", port=PORT, user=USER, password=_password(), dbname=database,
                           connect_timeout=5, autocommit=True)


def _create_cluster():
    with tempfile.TemporaryDirectory() as tmp:
        secret = Path(tmp) / "pw"
        secret.write_text(_password(), encoding="utf-8")
        code, out = _run("initdb", "-D", str(CLUSTER), "-U", USER, "-E", "UTF8", "--locale=C",
                         "--auth=scram-sha-256", f"--pwfile={secret}")
    if code:
        raise RuntimeError(f"Could not create the database cluster: {out[-800:]}")


def start():
    if not (CLUSTER / "PG_VERSION").is_file():
        _create_cluster()
    if _run("pg_ctl", "-D", str(CLUSTER), "status")[0] != 0:
        code, out = _run("pg_ctl", "-D", str(CLUSTER), "-l", str(CLUSTER / "server.log"), "-w",
                         "-o", f"-p {PORT} -c listen_addresses=127.0.0.1", "start")
        if code:
            raise RuntimeError(f"PostgreSQL did not start (is port {PORT} in use?): {out[-800:]}")


def stop():
    _run("pg_ctl", "-D", str(CLUSTER), "-m", "fast", "-w", "stop")


def url_for(data_dir: Path) -> str:
    """One database per data folder, so tests and trial runs never touch the real one."""
    data_dir = data_dir.resolve()
    name = "scriptmark" if data_dir == ROOT / "data" else "sm_" + hashlib.sha256(str(data_dir).lower().encode()).hexdigest()[:16]
    start()
    with _connect("postgres") as conn:
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone():
            conn.execute(f'CREATE DATABASE "{name}"')
    return f"postgresql+psycopg://{USER}:{_password()}@127.0.0.1:{PORT}/{name}"


if __name__ == "__main__":
    import sys
    stop() if sys.argv[1:] == ["stop"] else start()
