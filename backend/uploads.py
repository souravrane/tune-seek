import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

from fastapi import HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse

from security import TOO_MANY_MATCHES, client_address, require_admin

CHUNK = 1024 * 1024
FORM_OVERHEAD = 64 * 1024  # room for the multipart wrapper and the text fields


def too_large_message(max_bytes: int) -> str:
    return f"That file is too large. The limit is {max_bytes // (1024 * 1024)} MB."


@contextmanager
def temp_audio(file: UploadFile, max_bytes: int):
    """Copy an upload to a temporary file with a generated name, and delete it afterwards."""
    descriptor, name = tempfile.mkstemp(prefix="tuneseek-")
    path = Path(name)
    try:
        size = 0
        with os.fdopen(descriptor, "wb") as target:
            while chunk := file.file.read(CHUNK):
                size += len(chunk)
                if size > max_bytes:
                    raise HTTPException(413, too_large_message(max_bytes))
                target.write(chunk)
        yield path
    finally:
        path.unlink(missing_ok=True)


async def guard_uploads(request: Request, call_next):
    """Refuse what can be refused from the headers alone.

    Routes and their dependencies only run once the whole body has been received and spooled to
    disk, so without this anyone could make the server take in large files.
    """
    if request.method == "POST":
        state = request.app.state
        settings = state.settings
        if request.url.path == "/upload" and settings.admin_password:
            try:
                require_admin(request)
            except HTTPException as error:
                return JSONResponse({"detail": error.detail}, error.status_code)
        if request.url.path == "/match" and state.match_limiter.blocked(client_address(request)):
            return JSONResponse({"detail": TOO_MANY_MATCHES}, 429)
        limit = settings.match_max_bytes if request.url.path == "/match" else settings.upload_max_bytes
        length = request.headers.get("content-length", "")
        if not length.isdigit():
            return JSONResponse({"detail": "The request must declare its length."}, 411)
        if int(length) > limit + FORM_OVERHEAD:
            return JSONResponse({"detail": too_large_message(limit)}, 413)
    return await call_next(request)
