"""Application entry point. Run: uvicorn app.main:app (from backend/)."""
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import auth, exams, submissions
from .db import init_db

init_db()
app = FastAPI(title="ScriptMark AI")


@app.middleware("http")
async def csrf_guard(request: Request, call_next):
    # A cross-site form cannot set a custom header; SameSite=Strict is the first line of defence.
    if request.url.path.startswith("/api") and request.method not in ("GET", "HEAD", "OPTIONS") \
            and request.headers.get("x-requested-with") != "scriptmark":
        return JSONResponse({"detail": "Missing request header."}, status_code=403)
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def invalid_request(_request: Request, error: RequestValidationError):
    # Do not echo the input back: it may hold a password or a value JSON cannot represent (inf).
    return JSONResponse({"detail": [{"loc": e["loc"], "msg": e["msg"]} for e in error.errors()]}, status_code=422)


app.include_router(auth.router)
app.include_router(exams.router)
app.include_router(submissions.router)

DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not found."}, status_code=404)
        return FileResponse(DIST / "index.html")
