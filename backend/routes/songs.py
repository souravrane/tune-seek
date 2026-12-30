from fastapi import APIRouter, HTTPException, Request, UploadFile

from audio_processing.audio_fingerprinting import AudioError, extract_fingerprint
from audio_processing.hashing import create_hashes
from audio_processing.matcher import rank_matches
from models.schemas import Match, MatchResponse, SongList
from security import client_address
from uploads import temp_audio

router = APIRouter()


@router.get("/health")
def get_health():
    return {"status": "ok"}


@router.get("/songs")
def list_songs(request: Request) -> SongList:
    state = request.app.state
    return SongList(songs=state.catalogue.list_songs(), max_songs=state.settings.max_songs)


# A plain function, so FastAPI runs the CPU-heavy fingerprinting off the event loop.
@router.post("/match")
def match_audio(request: Request, file: UploadFile) -> MatchResponse:
    settings, catalogue = request.app.state.settings, request.app.state.catalogue
    if not request.app.state.match_limiter.allow(client_address(request)):
        raise HTTPException(429, "Too many tries. Wait a minute and try again.")

    with temp_audio(file, settings.match_max_bytes) as path:
        try:
            fingerprint = extract_fingerprint(path, duration=settings.match_seconds)
        except AudioError as error:
            raise HTTPException(400, str(error)) from error

    hashes = create_hashes(fingerprint)
    ranked = rank_matches(hashes, catalogue.find_hashes)
    songs = catalogue.get_songs([song_id for song_id, _ in ranked])
    matches = [Match(**songs[song_id], score=score) for song_id, score in ranked if song_id in songs]
    confident = bool(matches) and matches[0].score >= settings.match_min_score
    return MatchResponse(matches=matches, confident=confident, query_hashes=len(hashes))
