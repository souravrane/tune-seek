from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import Settings, load_settings
from routes.songs import router as song_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    if app.state.catalogue is None:
        from models.database import connect

        app.state.catalogue = connect(app.state.settings)
        app.state.catalogue.setup_indexes()
    yield


def create_app(settings: Settings | None = None, catalogue=None) -> FastAPI:
    settings = settings or load_settings()
    app = FastAPI(title="TuneSeek", description="Music recognition showcase API", lifespan=lifespan)
    app.state.settings = settings
    app.state.catalogue = catalogue
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.allowed_origins),
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["X-Admin-Password"],
    )
    app.include_router(song_router)
    return app


app = create_app()

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
