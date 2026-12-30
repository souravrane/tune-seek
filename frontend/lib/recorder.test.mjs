import assert from "node:assert/strict";
import { test } from "node:test";
import { MIC_CONSTRAINTS, pickMimeType } from "./recorder.mjs";

test("pickMimeType prefers opus, falls back to mp4, then empty", () => {
  assert.equal(pickMimeType(() => true), "audio/webm;codecs=opus");
  assert.equal(pickMimeType((type) => type === "audio/mp4"), "audio/mp4");
  assert.equal(pickMimeType(() => false), "");
});

test("voice processing is off, because it mangles music", () => {
  assert.deepEqual(MIC_CONSTRAINTS.audio, { echoCancellation: false, noiseSuppression: false, autoGainControl: false });
});
