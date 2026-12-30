import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

from fastapi import HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse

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


async def limit_body(request: Request, call_next):
    """Refuse oversized bodies before they are parsed, since parsing spools them to disk."""
    if request.method == "POST":
        settings = request.app.state.settings
        limit = settings.match_max_bytes if request.url.path == "/match" else settings.upload_max_bytes
        length = request.headers.get("content-length", "")
        if not length.isdigit():
            return JSONResponse({"detail": "The request must declare its length."}, 411)
        if int(length) > limit + FORM_OVERHEAD:
            return JSONResponse({"detail": too_large_message(limit)}, 413)
    return await call_next(request)
