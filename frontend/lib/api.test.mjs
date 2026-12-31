import assert from "node:assert/strict";
import { test } from "node:test";
import { ApiError, listSongs, matchAudio, uploadSong, verifyAdmin, withWake } from "./api.mjs";

const json = (body, status = 200) => async () => new Response(JSON.stringify(body), { status });

const fast = { intervalMs: 5, slowMs: 1000, maxWaitMs: 1000 };
const never = () => new Promise(() => {});

test("withWake retries while the backend wakes, then succeeds", async () => {
  let calls = 0;
  let waking = 0;
  const wakes = async () => {
    calls += 1;
    if (calls < 3) throw new ApiError(calls === 1 ? 0 : 503, "x");
    return "ok";
  };
  const out = await withWake(wakes, { ...fast, onWaking: () => (waking += 1) });
  assert.deepEqual([out, calls, waking], ["ok", 3, 1]);
});

test("withWake says it is waking when the host holds the request open", async () => {
  let waking = 0;
  const held = () => new Promise((resolve) => setTimeout(resolve, 60, "ok"));
  assert.equal(await withWake(held, { ...fast, slowMs: 10, onWaking: () => (waking += 1) }), "ok");
  assert.equal(waking, 1);
});

test("withWake gives up at maxWaitMs however slow each try is", async () => {
  const started = Date.now();
  let signal;
  const stuck = (given) => {
    signal = given;
    return never();
  };
  await assert.rejects(withWake(stuck, { ...fast, maxWaitMs: 40 }), { status: 0 });
  assert.ok(Date.now() - started < 500);
  assert.equal(signal.aborted, true, "the request in flight is dropped too");
});

test("withWake gives up at maxWaitMs when every try fails at once", async () => {
  const down = async () => {
    throw new ApiError(0, "down");
  };
  await assert.rejects(withWake(down, { ...fast, maxWaitMs: 40 }), { status: 0 });
});

test("withWake stops when the visitor cancels", async () => {
  const controller = new AbortController();
  setTimeout(() => controller.abort(), 10);
  await assert.rejects(withWake(never, { ...fast, signal: controller.signal }), { name: "AbortError" });
});

test("withWake does not retry a 400", async () => {
  let calls = 0;
  const bad = async () => {
    calls += 1;
    throw new ApiError(400, "bad");
  };
  await assert.rejects(withWake(bad, fast), { status: 400 });
  assert.equal(calls, 1);
});

test("a 503 the backend explains is final, one from the host is not", async () => {
  // Retrying our own 503 spent the visitor's tries, and ended in "Too many tries".
  let calls = 0;
  const counted = (respond) => () => {
    calls += 1;
    return respond();
  };
  const explained = counted(json({ detail: "The song catalogue is not available right now." }, 503));
  await assert.rejects(withWake(() => listSongs({ fetchImpl: explained }), fast), { status: 503 });
  assert.equal(calls, 1);

  calls = 0;
  const proxy = counted(() =>
    calls === 1 ? new Response("<html>", { status: 503 }) : new Response(JSON.stringify({ songs: [] })),
  );
  assert.deepEqual(await withWake(() => listSongs({ fetchImpl: proxy }), fast), { songs: [] });
  assert.equal(calls, 2);
});

test("matchAudio posts the blob as multipart field file", async () => {
  const seen = {};
  const fetchImpl = async (url, init) => {
    Object.assign(seen, { url, body: init.body });
    return new Response(JSON.stringify({ matches: [], confident: false, query_hashes: 3 }));
  };
  assert.equal((await matchAudio(new Blob(["x"]), { fetchImpl })).query_hashes, 3);
  assert.ok(seen.url.endsWith("/match") && seen.body.get("file") instanceof Blob);
});

test("errors carry the status and the backend's wording", async () => {
  const detail = "That clip is silent or too short to match.";
  await assert.rejects(matchAudio(new Blob(["x"]), { fetchImpl: json({ detail }, 400) }), { status: 400, detail });
});

test("errors without readable wording still say something", async () => {
  const isText = (error) => typeof error.detail === "string" && error.detail.length > 0;
  await assert.rejects(listSongs({ fetchImpl: json({ detail: [{ loc: ["body"] }] }, 422) }), isText);
  await assert.rejects(listSongs({ fetchImpl: async () => new Response("<html>", { status: 502 }) }), isText);
});

test("no response at all is status 0", async () => {
  const offline = async () => {
    throw new TypeError("Failed to fetch");
  };
  await assert.rejects(listSongs({ fetchImpl: offline }), { status: 0 });
});

test("admin calls send the password header", async () => {
  let header;
  const fetchImpl = async (_url, init) => {
    header = init.headers["X-Admin-Password"];
    return new Response(null, { status: 204 });
  };
  await verifyAdmin("pw", { fetchImpl });
  assert.equal(header, "pw");
});

test("uploadSong sends every field", async () => {
  let body;
  const song = { file: new Blob(["x"]), title: "A", artist: "B", url: "", image: "https://x.example/c.png" };
  const fetchImpl = async (_url, init) => {
    body = init.body;
    return new Response("{}", { status: 201 });
  };
  await uploadSong("pw", song, { fetchImpl });
  assert.deepEqual(["title", "artist", "url", "image"].map((k) => body.get(k)), ["A", "B", "", song.image]);
});
