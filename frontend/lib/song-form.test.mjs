import assert from "node:assert/strict";
import { test } from "node:test";
import { songProblem } from "./song-form.mjs";

const good = { file: { size: 1000 }, title: "A", artist: "B", url: "", image: "" };

test("a complete song has no problem", () => {
  assert.equal(songProblem(good), null);
  assert.equal(songProblem({ ...good, url: "https://x.example", image: "http://x.example/c.png" }), null);
});

test("each missing or bad field is named", () => {
  assert.match(songProblem({ ...good, file: null }), /audio file/);
  assert.match(songProblem({ ...good, file: { size: 31 * 1024 * 1024 } }), /30 MB/);
  assert.match(songProblem({ ...good, title: "  " }), /title/);
  assert.match(songProblem({ ...good, artist: "" }), /artist/);
  assert.match(songProblem({ ...good, url: "javascript:alert(1)" }), /song link/);
  assert.match(songProblem({ ...good, image: "cover.png" }), /cover image link/);
});
