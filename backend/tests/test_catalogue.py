import pytest


def test_add_list_and_shape(catalogue):
    song = catalogue.add_song("Paper Lanterns", "Mira Solano", [(5, 0), (6, 1)], url="https://x.example/s")
    assert set(song) == {"id", "name", "artist", "url", "image"} and song["image"] is None
    assert catalogue.count() == 1 and catalogue.list_songs() == [song]


def test_songs_are_listed_by_name_ignoring_case(catalogue):
    for name in ("banyan", "Copper", "Apricot"):
        catalogue.add_song(name, "x", [(1, 0)])
    assert [s["name"] for s in catalogue.list_songs()] == ["Apricot", "banyan", "Copper"]


def test_get_songs_by_id(catalogue):
    a, b = (catalogue.add_song(n, "x", [(1, 0)]) for n in "ab")
    assert catalogue.get_songs([a["id"], "unknown"]) == {a["id"]: a}


def test_find_hashes_batches_and_dedupes(catalogue):
    a = catalogue.add_song("A", "x", [(h, h) for h in range(2500)])
    rows = list(catalogue.find_hashes(list(range(2500)) * 2))
    assert len(rows) == 2500 and {r["tune_id"] for r in rows} == {a["id"]}
    assert set(rows[0]) >= {"tune_id", "hash", "offset"}


def test_delete_removes_hashes(catalogue):
    a = catalogue.add_song("A", "x", [(1, 0)])
    assert catalogue.delete_song(a["id"]) is True
    assert catalogue.count() == 0 and list(catalogue.find_hashes([1])) == []
    assert catalogue.delete_song("nope") is False


def test_failed_add_leaves_nothing_behind(catalogue, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("database went away")

    monkeypatch.setattr(catalogue.tunes, "insert_one", fail)
    with pytest.raises(RuntimeError):
        catalogue.add_song("A", "x", [(1, 0)])
    assert catalogue.count() == 0 and list(catalogue.find_hashes([1])) == []


def test_exists_ignores_case_and_spaces(catalogue):
    catalogue.add_song("Paper Lanterns", "Mira Solano", [(1, 0)])
    assert catalogue.exists("  paper lanterns ", "MIRA SOLANO")
    assert not catalogue.exists("Paper Lanterns", "Someone Else")
