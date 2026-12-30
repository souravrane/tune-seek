from audio_processing.matcher import rank_matches


def lookup(rows):
    return lambda values: [r for r in rows if r["hash"] in set(values)]


def test_ranks_by_aligned_offsets_not_raw_count():
    rows = [{"tune_id": "a", "hash": h, "offset": 100 + h} for h in range(10)]  # aligned
    rows += [{"tune_id": "b", "hash": h, "offset": 7 * h} for h in range(10)] * 2  # scattered
    ranked = rank_matches([(h, h) for h in range(10)], lookup(rows))
    assert ranked[0] == ("a", 10) and ranked[1][0] == "b" and ranked[1][1] < 10


def test_repeated_query_hash_pairs_with_every_offset():
    rows = [{"tune_id": "a", "hash": 9, "offset": 50}, {"tune_id": "a", "hash": 9, "offset": 51}]
    assert rank_matches([(9, 0), (9, 1)], lookup(rows)) == [("a", 3)]  # offset 50 twice, plus a neighbour


def test_top_n_and_empty():
    rows = [{"tune_id": t, "hash": 1, "offset": 0} for t in "abcd"]
    assert len(rank_matches([(1, 0)], lookup(rows))) == 3
    assert rank_matches([(1, 0)], lookup([])) == []
    assert rank_matches([], lookup(rows)) == []


def test_ties_break_by_id():
    rows = [{"tune_id": t, "hash": 1, "offset": 0} for t in "cab"]
    assert rank_matches([(1, 0)], lookup(rows)) == [("a", 1), ("b", 1), ("c", 1)]


def test_hits_split_between_neighbouring_offsets_count_together():
    # A clip that starts between two frames lands some of its hits one frame over.
    rows = [{"tune_id": "a", "hash": h, "offset": 100 + h + (h >= 6)} for h in range(11)]
    assert rank_matches([(h, h) for h in range(11)], lookup(rows)) == [("a", 11)]


def test_hits_further_apart_do_not_count_together():
    rows = [{"tune_id": "a", "hash": h, "offset": 100 + h + 2 * (h >= 6)} for h in range(11)]
    assert rank_matches([(h, h) for h in range(11)], lookup(rows)) == [("a", 6)]
