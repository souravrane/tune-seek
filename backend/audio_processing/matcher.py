from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping


def rank_matches(
    audio_hashes: list[tuple[int, int]],
    find_hashes: Callable[[list[int]], Iterable[Mapping]],
    top_n: int | None = 3,
) -> list[tuple[str, int]]:
    """Rank tunes by how many of the clip's hashes line up at one time offset. top_n=None returns all."""
    query_offsets = defaultdict(list)
    for hash_value, offset in audio_hashes:
        query_offsets[hash_value].append(offset)

    alignments = defaultdict(Counter)
    for row in find_hashes(list(query_offsets)):
        for offset in query_offsets[row["hash"]]:
            alignments[row["tune_id"]][row["offset"] - offset] += 1

    # Neighbouring offsets count together: a clip that starts between two frames splits its hits over both.
    scores = [
        (tune_id, max(count + counts.get(offset + 1, 0) for offset, count in counts.items()))
        for tune_id, counts in alignments.items()
    ]
    return sorted(scores, key=lambda item: (-item[1], item[0]))[:top_n]
