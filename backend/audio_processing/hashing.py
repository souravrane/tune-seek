def pack_hash(anchor_bin: int, target_bin: int, delta: int) -> int:
    """Pack a peak pair into one integer: 11 bits per frequency bin, 3 bits for the frame gap."""
    return anchor_bin << 14 | target_bin << 3 | delta


def create_hashes(fingerprint, tag_range: int = 5) -> list[tuple[int, int]]:
    """Pair each peak with the ones just after it; returns (packed hash, anchor frame)."""
    hashes = []
    for i, (anchor_time, anchor_bin) in enumerate(fingerprint):
        for target_time, target_bin in fingerprint[i + 1 : i + tag_range]:
            delta = target_time - anchor_time
            if delta < 8:  # silent frames are skipped, so a gap can outgrow its 3 bits
                hashes.append((pack_hash(anchor_bin, target_bin, delta), anchor_time))
    return hashes
