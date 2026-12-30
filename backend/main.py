from contextlib import asynccontextmanager
from threading import BoundedSemaphore, Lock

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError

from config import Settings, load_settings
from routes.admin import router as admin_router
from routes.songs import router as song_router
from security import RateLimiter
from uploads import guard_uploads
from utils.logger import logger


@asynccontextmanager
async def lifespan(app: FastAPI):
    if app.state.catalogue is None:
        from models.database import connect

        app.state.catalogue = connect(app.state.settings)
        app.state.catalogue.setup_indexes()
        app.state.catalogue.remove_leftovers()
    yield


def database_unavailable(request: Request, error: PyMongoError) -> JSONResponse:
    logger.error("Database error: %s", error)
    return JSONResponse({"detail": "The song catalogue is not available right now. Try again soon."}, 503)


def create_app(settings: Settings | None = None, catalogue=None) -> FastAPI:
    settings = settings or load_settings()
    app = FastAPI(title="TuneSeek", description="Music recognition showcase API", lifespan=lifespan)
    app.state.settings = settings
    app.state.catalogue = catalogue
    app.state.match_limiter = RateLimiter(settings.match_rate_limit, 60)
    app.state.admin_limiter = RateLimiter(settings.admin_fail_limit, 15 * 60)
    app.state.match_slots = BoundedSemaphore(settings.match_concurrency)
    app.state.upload_lock = Lock()
    app.add_exception_handler(PyMongoError, database_unavailable)
    app.middleware("http")(guard_uploads)
    # Added last so it wraps everything: refusals need CORS headers too, or the browser hides them.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.allowed_origins),
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["X-Admin-Password"],
    )
    app.include_router(song_router)
    if settings.admin_password:
        app.include_router(admin_router)
    else:
        logger.warning("ADMIN_PASSWORD is not set, so the admin routes are switched off.")
    return app


app = create_app()

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
