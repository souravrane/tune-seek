import subprocess

import pytest
from conftest import clip, write_wav


@pytest.mark.parametrize(
    "args,ext",
    [(["-c:a", "libopus", "-b:a", "32k"], "webm"), (["-c:a", "aac", "-b:a", "64k"], "mp4")],
)
def test_browser_recording_formats_match(client, indexed, tmp_path, args, ext):
    src = write_wav(tmp_path, clip(2, seconds=8.0), "c.wav")
    out = tmp_path / f"c.{ext}"
    subprocess.run(["ffmpeg", "-y", "-i", src, *args, out], check=True, capture_output=True)
    body = client.post("/match", files={"file": ("blob", out.read_bytes(), "application/octet-stream")}).json()
    assert body["matches"][0]["id"] == indexed[2]["id"]


def test_playlists_are_refused(client, indexed, tmp_path):
    # ffmpeg follows playlists, so an uploaded one could make the server open other files or addresses.
    target = write_wav(tmp_path, clip(2), "private.wav")
    playlist = f"ffconcat version 1.0\nfile '{target}'\n".encode()
    hls = f"#EXTM3U\n#EXT-X-TARGETDURATION:6\n#EXTINF:6,\n{target}\n#EXT-X-ENDLIST\n".encode()
    for data in (playlist, hls):
        assert client.post("/match", files={"file": ("x.m3u8", data, "audio/mpegurl")}).status_code == 400
