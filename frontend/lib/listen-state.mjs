const MIC_ERRORS = new Set(["NotAllowedError", "NotFoundError", "NotReadableError", "SecurityError", "NotSupportedError"]);
const MIN_BAR = 0.02;

export const initialState = { view: "idle" };

export function viewForResponse({ matches, confident }) {
  if (matches.length === 0) return "nothing";
  return confident ? "result" : "notConfident";
}

export function errorKind(error) {
  if (MIC_ERRORS.has(error?.name)) return "micBlocked";
  if (error?.status === 429) return "rateLimited";
  if (error?.status === 413) return "tooLarge";
  if (error?.status === 400) return "badAudio";
  return error?.status > 0 ? "refused" : "unreachable";
}

/** Bar length relative to the best score, kept visible for any score above zero. */
export function barScale(score, bestScore) {
  return score > 0 ? Math.max(MIN_BAR, score / bestScore) : 0;
}

export function reduce(state, event) {
  switch (event.type) {
    case "listen":
      return { view: "requesting" };
    case "recordingStarted":
      return { view: "listening", secondsLeft: event.seconds };
    case "tick":
      return { view: "listening", secondsLeft: event.secondsLeft };
    case "recorded":
    case "fileChosen":
      return { view: "matching" };
    case "waking":
      return { view: "waking" };
    case "matched":
      return { view: viewForResponse(event.response), response: event.response };
    case "failed":
      return { view: "error", kind: errorKind(event.error), detail: event.error?.detail };
    case "cancel":
    case "reset":
      return initialState;
    default:
      return state;
  }
}

export const countSongs = (count) => `${count} ${count === 1 ? "song" : "songs"}`;

const ANNOUNCEMENTS = {
  listening: "Listening.",
  matching: "Comparing with the catalogue.",
  waking: "Waking the server. This can take up to a minute.",
  notConfident: "Nothing matched strongly.",
  nothing: "No song in the catalogue shares anything with that clip.",
  error: "That did not work. Details are on the page.",
};

/** One line for the screen reader's live region. */
export function announce({ view, response }) {
  if (view !== "result") return ANNOUNCEMENTS[view] ?? "";
  const best = response.matches[0];
  return `Best match: ${best.name} by ${best.artist}, score ${best.score}.`;
}
