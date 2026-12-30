export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// No response, or a hosting proxy answering for a backend that is asleep or restarting.
const WAKING_STATUSES = new Set([0, 502, 503, 504]);

export class ApiError extends Error {
  constructor(status, detail) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

async function request(path, init, fetchImpl = fetch) {
  let response;
  try {
    response = await fetchImpl(API_URL + path, init);
  } catch {
    throw new ApiError(0, "The server is not responding.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = typeof body?.detail === "string" ? body.detail : "Something went wrong. Try again.";
    throw new ApiError(response.status, detail);
  }
  return response.status === 204 ? null : response.json();
}

function form(fields) {
  const body = new FormData();
  for (const [name, value] of Object.entries(fields)) body.append(name, value ?? "");
  return body;
}

const admin = (password) => ({ "X-Admin-Password": password });

export const listSongs = (fetchImpl) => request("/songs", {}, fetchImpl);

export const matchAudio = (blob, fetchImpl) =>
  request("/match", { method: "POST", body: form({ file: blob }) }, fetchImpl);

export const verifyAdmin = (password, fetchImpl) =>
  request("/admin/verify", { headers: admin(password) }, fetchImpl);

export const uploadSong = (password, { file, title, artist, url, image }, fetchImpl) =>
  request(
    "/upload",
    { method: "POST", headers: admin(password), body: form({ file, title, artist, url, image }) },
    fetchImpl,
  );

export const deleteSong = (password, id, fetchImpl) =>
  request(`/songs/${encodeURIComponent(id)}`, { method: "DELETE", headers: admin(password) }, fetchImpl);

const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** Run fn, retrying while the backend wakes up. onWaking is called once, on the first retry. */
export async function withWake(fn, { onWaking, maxWaitMs = 90000, intervalMs = 5000, sleep = pause } = {}) {
  for (let waited = 0; ; waited += intervalMs) {
    try {
      return await fn();
    } catch (error) {
      if (!WAKING_STATUSES.has(error?.status) || waited >= maxWaitMs) throw error;
      if (waited === 0) onWaking?.();
      await sleep(intervalMs);
    }
  }
}
