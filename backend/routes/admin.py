from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request, UploadFile

from audio_processing.audio_fingerprinting import AudioError, extract_fingerprint
from audio_processing.hashing import create_hashes
from models.schemas import Song
from security import require_admin
from uploads import temp_audio

router = APIRouter(dependencies=[Depends(require_admin)])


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
    if catalogue.count() >= settings.max_songs:
        raise HTTPException(409, f"The catalogue is full ({settings.max_songs} songs). Remove a song first.")
    if catalogue.exists(title, artist):
        raise HTTPException(409, "That song is already in the catalogue.")

    with temp_audio(file, settings.upload_max_bytes) as path:
        try:
            fingerprint = extract_fingerprint(path)
        except AudioError as error:
            raise HTTPException(400, str(error)) from error
    return Song(**catalogue.add_song(title, artist, create_hashes(fingerprint), url=url, image=image))


@router.delete("/songs/{song_id}", status_code=204)
def delete_song(request: Request, song_id: str) -> None:
    if not request.app.state.catalogue.delete_song(song_id):
        raise HTTPException(404, "No such song.")


def _link(value: str, label: str) -> str | None:
    """Links are rendered on the public page, so only web addresses are accepted."""
    value = value.strip()
    if not value:
        return None
    if not value.lower().startswith(("http://", "https://")):
        raise HTTPException(422, f"The {label} must start with http:// or https://.")
    return value
