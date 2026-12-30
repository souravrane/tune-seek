export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// What a hosting proxy answers for a backend that is asleep or restarting. Zero is no answer at all.
const WAKING_STATUSES = new Set([0, 502, 503, 504]);

export class ApiError extends Error {
  /** waking: whether the backend may simply not be up yet, so trying again makes sense. */
  constructor(status, detail, waking = WAKING_STATUSES.has(status)) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
    this.waking = waking;
  }
}

async function request(path, init, { fetchImpl = fetch, signal } = {}) {
  let response;
  try {
    response = await fetchImpl(API_URL + path, { ...init, signal });
  } catch {
    throw new ApiError(0, "The server is not responding.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    // An explanation means our backend answered, so it is awake whatever the status says.
    if (typeof body?.detail === "string") throw new ApiError(response.status, body.detail, false);
    throw new ApiError(response.status, "Something went wrong. Try again.");
  }
  return response.status === 204 ? null : response.json();
}

function form(fields) {
  const body = new FormData();
  for (const [name, value] of Object.entries(fields)) body.append(name, value ?? "");
  return body;
}

const admin = (password) => ({ "X-Admin-Password": password });

// Every call takes { signal } as its last argument, and tests pass { fetchImpl }.
export const listSongs = (options) => request("/songs", {}, options);

export const matchAudio = (blob, options) =>
  request("/match", { method: "POST", body: form({ file: blob }) }, options);

export const verifyAdmin = (password, options) => request("/admin/verify", { headers: admin(password) }, options);

export const uploadSong = (password, { file, title, artist, url, image }, options) =>
  request(
    "/upload",
    { method: "POST", headers: admin(password), body: form({ file, title, artist, url, image }) },
    options,
  );

export const deleteSong = (password, id, options) =>
  request(`/songs/${encodeURIComponent(id)}`, { method: "DELETE", headers: admin(password) }, options);

const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/**
 * Run fn(signal), retrying while the backend wakes up, for at most maxWaitMs in all.
 * onWaking is called once: on the first retry, or after slowMs when the host holds the request open.
 * Rejects with an AbortError when the caller's own signal aborts.
 */
export async function withWake(
  fn,
  { onWaking, signal, maxWaitMs = 90000, intervalMs = 5000, slowMs = 6000 } = {},
) {
  const stop = new AbortController();
  const stopped = new Promise((_, reject) => {
    stop.signal.addEventListener("abort", () => reject(stop.signal.reason), { once: true });
  });
  stopped.catch(() => {});
  const cancel = () => stop.abort(signal.reason);
  if (signal?.aborted) cancel();
  signal?.addEventListener("abort", cancel, { once: true });

  let told = false;
  const tell = () => {
    if (!told) onWaking?.();
    told = true;
  };
  const slow = setTimeout(tell, slowMs);
  const deadline = setTimeout(() => stop.abort(new ApiError(0, "The server is not responding.")), maxWaitMs);
  try {
    for (;;) {
      try {
        return await Promise.race([stopped, fn(stop.signal)]);
      } catch (error) {
        if (stop.signal.aborted) throw stop.signal.reason;
        if (!error?.waking) throw error;
        tell();
        await Promise.race([stopped, pause(intervalMs)]);
      }
    }
  } finally {
    clearTimeout(slow);
    clearTimeout(deadline);
    signal?.removeEventListener("abort", cancel);
  }
}
