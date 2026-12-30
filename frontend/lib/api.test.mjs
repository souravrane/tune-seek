import assert from "node:assert/strict";
import { test } from "node:test";
import { ApiError, listSongs, matchAudio, uploadSong, verifyAdmin, withWake } from "./api.mjs";

const json = (body, status = 200) => async () => new Response(JSON.stringify(body), { status });

test("withWake retries while the backend wakes, then succeeds", async () => {
  let calls = 0;
  let waking = 0;
  const wakes = async () => {
    calls += 1;
    if (calls < 3) throw new ApiError(calls === 1 ? 0 : 503, "x");
    return "ok";
  };
  const out = await withWake(wakes, { onWaking: () => (waking += 1), sleep: async () => {} });
  assert.deepEqual([out, calls, waking], ["ok", 3, 1]);
});

test("withWake gives up after maxWaitMs and rethrows", async () => {
  let calls = 0;
  const down = async () => {
    calls += 1;
    throw new ApiError(0, "down");
  };
  await assert.rejects(withWake(down, { maxWaitMs: 10000, intervalMs: 5000, sleep: async () => {} }), { status: 0 });
  assert.equal(calls, 3);
});

test("withWake does not retry a 400", async () => {
  let calls = 0;
  const bad = async () => {
    calls += 1;
    throw new ApiError(400, "bad");
  };
  await assert.rejects(withWake(bad, { sleep: async () => {} }), { status: 400 });
  assert.equal(calls, 1);
});

test("matchAudio posts the blob as multipart field file", async () => {
  const seen = {};
  const fetchImpl = async (url, init) => {
    Object.assign(seen, { url, body: init.body });
    return new Response(JSON.stringify({ matches: [], confident: false, query_hashes: 3 }));
  };
  assert.equal((await matchAudio(new Blob(["x"]), fetchImpl)).query_hashes, 3);
  assert.ok(seen.url.endsWith("/match") && seen.body.get("file") instanceof Blob);
});

test("errors carry the status and the backend's wording", async () => {
  const detail = "That clip is silent or too short to match.";
  await assert.rejects(matchAudio(new Blob(["x"]), json({ detail }, 400)), { status: 400, detail });
});

test("errors without readable wording still say something", async () => {
  const isText = (error) => typeof error.detail === "string" && error.detail.length > 0;
  await assert.rejects(listSongs(json({ detail: [{ loc: ["body"] }] }, 422)), isText);
  await assert.rejects(listSongs(async () => new Response("<html>", { status: 502 })), isText);
});

test("no response at all is status 0", async () => {
  const offline = async () => {
    throw new TypeError("Failed to fetch");
  };
  await assert.rejects(listSongs(offline), { status: 0 });
});

test("admin calls send the password header", async () => {
  let header;
  await verifyAdmin("pw", async (_url, init) => {
    header = init.headers["X-Admin-Password"];
    return new Response(null, { status: 204 });
  });
  assert.equal(header, "pw");
});

test("uploadSong sends every field", async () => {
  let body;
  const song = { file: new Blob(["x"]), title: "A", artist: "B", url: "", image: "https://x.example/c.png" };
  await uploadSong("pw", song, async (_url, init) => {
    body = init.body;
    return new Response("{}", { status: 201 });
  });
  assert.deepEqual(["title", "artist", "url", "image"].map((k) => body.get(k)), ["A", "B", "", song.image]);
});
