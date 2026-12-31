from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request, UploadFile
from pymongo.errors import DuplicateKeyError

from audio_processing.audio_fingerprinting import HOP_LENGTH, SAMPLE_RATE, AudioError, extract_fingerprint
from audio_processing.hashing import create_hashes
from audio_processing.matcher import rank_matches
from models.schemas import Song
from security import require_admin
from uploads import temp_audio

router = APIRouter(dependencies=[Depends(require_admin)])

DUPLICATE = "That song is already in the catalogue."
SAMPLE_SECONDS = 20
# A re-encoded copy lines up 32% or more of its hashes; two different songs under 1% (docs/mic-test-results.md).
SAME_AUDIO_SHARE = 0.05
SAME_AUDIO_MIN = 20  # so a sparse recording is not a duplicate over a few chance hits


@router.get("/admin/verify", status_code=204)
def verify() -> None:
    """Reaching this route means the password was right."""


@router.post("/upload", status_code=201)
def upload_song(
    request: Request,
    file: UploadFile,
    title: Annotated[str, Form()],
    artist: Annotated[str, Form()],
    url: Annotated[str, Form()] = "",
    image: Annotated[str, Form()] = "",
) -> Song:
    settings, catalogue = request.app.state.settings, request.app.state.catalogue
    title, artist = title.strip(), artist.strip()
    if not title or not artist:
        raise HTTPException(422, "Enter a title and an artist.")
    url, image = _link(url, "song link"), _link(image, "cover image link")

    # One upload at a time, so two at once cannot both pass the checks.
    with request.app.state.upload_lock:
        if catalogue.count() >= settings.max_songs:
            raise HTTPException(409, f"The catalogue is full ({settings.max_songs} songs). Remove a song first.")
        if catalogue.exists(title, artist):
            raise HTTPException(409, DUPLICATE)
        try:
            with temp_audio(file, settings.upload_max_bytes) as path:
                hashes = create_hashes(extract_fingerprint(path))
            if not hashes:
                raise AudioError("There is too little sound in that file to recognise.")
            if same := _same_audio(catalogue, hashes):
                raise HTTPException(409, f"That audio is already in the catalogue as {same}.")
            return Song(**catalogue.add_song(title, artist, hashes, url=url, image=image))
        except AudioError as error:
            raise HTTPException(400, str(error)) from error
        except DuplicateKeyError as error:
            raise HTTPException(409, DUPLICATE) from error


@router.delete("/songs/{song_id}", status_code=204)
def delete_song(request: Request, song_id: str) -> None:
    if not request.app.state.catalogue.delete_song(song_id):
        raise HTTPException(404, "No such song.")


def middle_seconds(hashes: list[tuple[int, int]], seconds: float) -> list[tuple[int, int]]:
    """The hashes from the middle of a song."""
    half = seconds * SAMPLE_RATE / HOP_LENGTH / 2
    centre = (hashes[0][1] + hashes[-1][1] + 1) / 2
    return [item for item in hashes if centre - half <= item[1] < centre + half]


def _same_audio(catalogue, hashes: list[tuple[int, int]]) -> str | None:
    """The name of the song that this one's middle lines up with, if there is one."""
    sample = middle_seconds(hashes, SAMPLE_SECONDS)
    for song_id, score in rank_matches(sample, catalogue.find_hashes, top_n=None):
        if score < max(SAME_AUDIO_MIN, len(sample) * SAME_AUDIO_SHARE):
            return None
        if song := catalogue.get_songs([song_id]).get(song_id):
            return song["name"]
    return None


def _link(value: str, label: str) -> str | None:
    """Links are rendered on the public page, so only web addresses are accepted."""
    value = value.strip()
    if not value:
        return None
    if not value.lower().startswith(("http://", "https://")):
        raise HTTPException(422, f"The {label} must start with http:// or https://.")
    return value
