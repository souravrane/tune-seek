import { MicrophoneIcon } from "@phosphor-icons/react";

const ROUND = "relative grid size-32 place-items-center rounded-full bg-accent text-on-accent";

/** The one big control: a button when ready, a countdown while recording. */
export default function ListenControl({ state, onListen, onCancel }) {
  if (state.view === "listening") {
    return (
      <>
        <div className={ROUND}>
          <span className="pulse-ring" />
          <span className="pulse-ring" />
          <span className="font-mono text-4xl font-medium" aria-hidden>{state.secondsLeft}</span>
        </div>
        <p className="title-2">Listening</p>
        <p className="caption-2 text-muted">
          {state.secondsLeft} {state.secondsLeft === 1 ? "second" : "seconds"} left
        </p>
        <button type="button" className="btn btn-ghost button-sm" onClick={onCancel} autoFocus>Cancel</button>
      </>
    );
  }

  const waiting = state.view === "requesting";
  return (
    <>
      <button
        type="button"
        aria-label="Listen"
        className={`${ROUND} motion cursor-pointer hover:scale-[1.04] active:scale-[0.98] disabled:cursor-default disabled:opacity-50`}
        onClick={onListen}
        disabled={waiting}
      >
        <MicrophoneIcon weight="fill" size={48} aria-hidden />
      </button>
      <p className="title-2">{waiting ? "Allow the microphone to start" : "Tap to listen"}</p>
      {waiting && <button type="button" className="btn btn-ghost button-sm" onClick={onCancel}>Cancel</button>}
    </>
  );
}
