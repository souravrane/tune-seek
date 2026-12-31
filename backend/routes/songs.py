from fastapi import APIRouter, HTTPException, Request, UploadFile

from audio_processing.audio_fingerprinting import AudioError, extract_fingerprint
from audio_processing.hashing import create_hashes
from audio_processing.matcher import rank_matches
from models.schemas import Match, MatchResponse, SongList
from security import TOO_MANY_MATCHES, client_address
from uploads import temp_audio
from utils.logger import logger

router = APIRouter()

TOP_MATCHES = 3


# Async, so it never queues behind slow matches for a worker thread.
@router.get("/health")
async def get_health():
    return {"status": "ok"}


@router.get("/songs")
def list_songs(request: Request) -> SongList:
    state = request.app.state
    return SongList(songs=state.catalogue.list_songs(), max_songs=state.settings.max_songs)


# A plain function, so FastAPI runs the CPU-heavy fingerprinting off the event loop.
@router.post("/match")
def match_audio(request: Request, file: UploadFile) -> MatchResponse:
    state = request.app.state
    settings, catalogue = state.settings, state.catalogue
    if not state.match_limiter.allow(client_address(request)):
        raise HTTPException(429, TOO_MANY_MATCHES)

    if not state.match_slots.acquire(timeout=settings.match_queue_seconds):
        raise HTTPException(503, "The server is busy right now. Try again in a moment.")
    try:
        with temp_audio(file, settings.match_max_bytes) as path:
            hashes = create_hashes(extract_fingerprint(path, duration=settings.match_seconds))
        ranked = rank_matches(hashes, catalogue.find_hashes, top_n=None)
    except AudioError as error:
        raise HTTPException(400, str(error)) from error
    finally:
        state.match_slots.release()

    # Cut to three only after dropping ids without a song, such as an upload still being stored.
    songs = catalogue.get_songs([song_id for song_id, _ in ranked])
    matches = [Match(**songs[song_id], score=score) for song_id, score in ranked if song_id in songs][:TOP_MATCHES]
    logger.info("Match: %s", ", ".join(f"{match.name} {match.score}" for match in matches) or "nothing in common")
    confident = bool(matches) and matches[0].score >= settings.match_min_score
    return MatchResponse(matches=matches, confident=confident, query_hashes=len(hashes))
