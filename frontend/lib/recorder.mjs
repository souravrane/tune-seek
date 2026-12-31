const MIME_TYPES = ["audio/webm;codecs=opus", "audio/mp4"];

// Browsers tune the microphone for speech by default, which strips out exactly what music matching needs.
export const MIC_CONSTRAINTS = {
  audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false },
};

export const pickMimeType = (isSupported) => MIME_TYPES.find(isSupported) ?? "";

/**
 * Record from the microphone. Rejects with the browser's own error when access is refused,
 * and with an AbortError when the signal aborts. Always releases the microphone.
 */
export async function recordClip({ seconds = 10, onStart, onTick, signal }) {
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
    throw new DOMException("This browser cannot record audio.", "NotSupportedError");
  }
  const stream = await navigator.mediaDevices.getUserMedia(MIC_CONSTRAINTS);
  let timer;
  try {
    signal?.throwIfAborted();
    const mimeType = pickMimeType((type) => MediaRecorder.isTypeSupported(type));
    const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
    const chunks = [];
    recorder.ondataavailable = (event) => chunks.push(event.data);

    await new Promise((resolve, reject) => {
      recorder.onstop = resolve;
      recorder.onerror = (event) => reject(event.error);
      signal?.addEventListener("abort", () => reject(signal.reason), { once: true });
      recorder.start();
      onStart?.(seconds);
      const endsAt = performance.now() + seconds * 1000;
      timer = setInterval(() => {
        const secondsLeft = Math.ceil((endsAt - performance.now()) / 1000);
        if (secondsLeft > 0) onTick?.(secondsLeft);
        else if (recorder.state === "recording") recorder.stop();
      }, 250);
    });
    return new Blob(chunks, { type: recorder.mimeType });
  } finally {
    clearInterval(timer);
    stream.getTracks().forEach((track) => track.stop());
  }
}
