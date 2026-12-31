import unicodedata
from collections.abc import Iterator

from bson import ObjectId
from pymongo import MongoClient

LOOKUP_BATCH = 1000


class Catalogue:
    """Songs and their fingerprint hashes."""

    def __init__(self, db):
        self.tunes = db.tunes
        self.hashes = db.hashes

    def setup_indexes(self) -> None:
        self.tunes.create_index("tune_id", unique=True)
        self.tunes.create_index("key", unique=True)
        self.hashes.create_index("hash")
        self.hashes.create_index("tune_id")

    def remove_leftovers(self) -> None:
        """Delete hashes without a song, left behind if the server stopped in the middle of an upload."""
        self.hashes.delete_many({"tune_id": {"$nin": self.tunes.distinct("tune_id")}})

    def count(self) -> int:
        return self.tunes.count_documents({})

    def list_songs(self) -> list[dict]:
        return sorted(map(_song, self.tunes.find()), key=lambda song: song["name"].casefold())

    def get_songs(self, ids: list[str]) -> dict[str, dict]:
        return {doc["tune_id"]: _song(doc) for doc in self.tunes.find({"tune_id": {"$in": ids}})}

    def exists(self, name: str, artist: str) -> bool:
        return self.tunes.count_documents({"key": _key(name, artist)}) > 0

    def add_song(self, name, artist, hashes: list[tuple[int, int]], url=None, image=None) -> dict:
        tune_id = str(ObjectId())
        tune = {"tune_id": tune_id, "name": name, "artist": artist, "url": url, "image": image}
        tune["key"] = _key(name, artist)
        try:
            # The tune goes last, so a song is never listed before it can be matched.
            self.hashes.insert_many([{"tune_id": tune_id, "hash": h, "offset": t} for h, t in hashes])
            self.tunes.insert_one(tune)
        except Exception:
            self.hashes.delete_many({"tune_id": tune_id})
            raise
        return _song(tune)

    def delete_song(self, song_id: str) -> bool:
        # Hashes first: if this stops halfway the song is still listed, so it can be removed again.
        self.hashes.delete_many({"tune_id": song_id})
        return self.tunes.delete_one({"tune_id": song_id}).deleted_count > 0

    def find_hashes(self, hash_values: list[int]) -> Iterator[dict]:
        unique = list(set(hash_values))
        fields = {"_id": 0, "tune_id": 1, "hash": 1, "offset": 1}
        for start in range(0, len(unique), LOOKUP_BATCH):
            yield from self.hashes.find({"hash": {"$in": unique[start : start + LOOKUP_BATCH]}}, fields)


def connect(settings) -> Catalogue:
    client = MongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=10_000)
    return Catalogue(client[settings.db_name])


def _song(doc: dict) -> dict:
    return {"id": doc["tune_id"], **{field: doc[field] for field in ("name", "artist", "url", "image")}}


def _key(name: str, artist: str) -> str:
    """The same for names that look the same: case, spacing and accent encoding do not count."""
    return "\n".join(" ".join(unicodedata.normalize("NFKC", part).casefold().split()) for part in (name, artist))
