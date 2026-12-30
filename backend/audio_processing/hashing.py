from itertools import islice

PAIRS_PER_PEAK = 8
MIN_GAP = 1
MAX_GAP = 63  # frames; the most 6 bits can hold


def pack_hash(anchor_bin: int, target_bin: int, delta: int) -> int:
    """Pack a peak pair into one integer: 11 bits per frequency bin, 6 bits for the frame gap."""
    return anchor_bin << 17 | target_bin << 6 | delta


def create_hashes(fingerprint) -> list[tuple[int, int]]:
    """Pair each peak with several of the ones after it; returns (packed hash, anchor frame)."""
    hashes = []
    for i, (anchor_time, anchor_bin) in enumerate(fingerprint):
        pairs = 0
        for target_time, target_bin in islice(fingerprint, i + 1, None):
            delta = target_time - anchor_time
            if delta > MAX_GAP or pairs == PAIRS_PER_PEAK:
                break
            if delta >= MIN_GAP:
                hashes.append((pack_hash(anchor_bin, target_bin, delta), anchor_time))
                pairs += 1
    return hashes
