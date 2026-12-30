from pydantic import BaseModel


class Song(BaseModel):
    id: str
    name: str
    artist: str
    url: str | None
    image: str | None


class Match(Song):
    score: int


class MatchResponse(BaseModel):
    matches: list[Match]
    confident: bool
    query_hashes: int


class SongList(BaseModel):
    songs: list[Song]
    max_songs: int
