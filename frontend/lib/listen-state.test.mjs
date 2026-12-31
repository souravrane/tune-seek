import assert from "node:assert/strict";
import { test } from "node:test";
import { ApiError } from "./api.mjs";
import { announce, barScale, countSongs, errorKind, initialState, reduce, viewForResponse } from "./listen-state.mjs";

test("response maps to the right view", () => {
  assert.equal(viewForResponse({ matches: [], confident: false }), "nothing");
  assert.equal(viewForResponse({ matches: [{ score: 214 }], confident: true }), "result");
  assert.equal(viewForResponse({ matches: [{ score: 9 }], confident: false }), "notConfident");
});

test("listen flow", () => {
  let s = reduce(initialState, { type: "listen" });
  assert.equal(s.view, "requesting");
  s = reduce(s, { type: "recordingStarted", seconds: 10 });
  assert.deepEqual(s, { view: "listening", secondsLeft: 10 });
  assert.deepEqual(reduce(s, { type: "tick", secondsLeft: 9 }), { view: "listening", secondsLeft: 9 });
  assert.equal(reduce(s, { type: "cancel" }).view, "idle");
  s = reduce(reduce(s, { type: "recorded" }), { type: "waking" });
  assert.equal(s.view, "waking");
  const response = { matches: [], confident: false };
  assert.deepEqual(reduce(s, { type: "matched", response }), { view: "nothing", response });
  assert.deepEqual(reduce(s, { type: "reset" }), initialState);
});

test("choosing a file goes straight to matching", () => {
  assert.equal(reduce(initialState, { type: "fileChosen" }).view, "matching");
});

test("failures keep the kind and the backend's wording", () => {
  const error = new ApiError(400, "That clip is silent or too short to match.");
  assert.deepEqual(reduce({ view: "matching" }, { type: "failed", error }), {
    view: "error",
    kind: "badAudio",
    detail: "That clip is silent or too short to match.",
  });
});

test("error kinds", () => {
  for (const name of ["NotAllowedError", "NotFoundError", "NotReadableError"]) {
    assert.equal(errorKind({ name }), "micBlocked");
  }
  assert.equal(errorKind(new ApiError(429, "x")), "rateLimited");
  assert.equal(errorKind(new ApiError(413, "x")), "tooLarge");
  assert.equal(errorKind(new ApiError(400, "x")), "badAudio");
  assert.equal(errorKind(new ApiError(0, "x")), "unreachable");
  assert.equal(errorKind(new ApiError(503, "The server is busy right now.")), "refused");
  assert.equal(errorKind(new ApiError(500, "x")), "refused");
});

test("bar scale", () => {
  assert.equal(barScale(214, 214), 1);
  assert.ok(Math.abs(barScale(31, 214) - 0.145) < 0.001);
  assert.equal(barScale(1, 1000), 0.02);
  assert.equal(barScale(0, 214), 0);
  assert.equal(barScale(0, 0), 0);
});

test("song counts read naturally", () => {
  assert.equal(countSongs(1), "1 song");
  assert.equal(countSongs(20), "20 songs");
});

test("outcomes are announced to screen readers, countdown ticks are not", () => {
  const matches = [{ name: "Paper Lanterns", artist: "Mira Solano", score: 214 }];
  assert.equal(announce({ view: "result", response: { matches } }), "Best match: Paper Lanterns by Mira Solano, score 214.");
  assert.equal(announce({ view: "listening", secondsLeft: 9 }), announce({ view: "listening", secondsLeft: 3 }));
  for (const view of ["matching", "waking", "notConfident", "nothing", "error"]) assert.ok(announce({ view }));
  assert.equal(announce({ view: "idle" }), "");
});
