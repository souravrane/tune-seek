"use client";

import {
  ClockIcon, EarIcon, FileAudioIcon, MicrophoneIcon, MicrophoneSlashIcon, UploadSimpleIcon, WarningIcon, WifiSlashIcon,
} from "@phosphor-icons/react";
import { useEffect, useReducer, useRef, useState } from "react";
import CatalogueList from "@/components/CatalogueList";
import ListenControl from "@/components/ListenControl";
import Notice from "@/components/Notice";
import ResultList, { ResultSkeleton } from "@/components/ResultList";
import Shell from "@/components/Shell";
import { ApiError, listSongs, matchAudio, withWake } from "@/lib/api.mjs";
import { announce, countSongs, initialState, reduce } from "@/lib/listen-state.mjs";
import { recordClip } from "@/lib/recorder.mjs";

const RECORD_SECONDS = 10;
const MAX_CLIP_BYTES = 10 * 1024 * 1024;

const ERRORS = {
  rateLimited: { icon: ClockIcon, title: "Too many tries", text: "Wait a minute and try again." },
  tooLarge: { icon: FileAudioIcon, title: "That file is over 10 MB", text: "Choose a shorter clip." },
  badAudio: { icon: FileAudioIcon, title: "That clip did not work" },
  refused: { icon: WarningIcon, title: "That did not work" },
  unreachable: {
    icon: WifiSlashIcon,
    title: "The server is not responding",
    text: "Check your connection and try again.",
  },
};

export default function ListenPage() {
  const [state, dispatch] = useReducer(reduce, initialState);
  const [songs, setSongs] = useState(null);
  const attempt = useRef(null); // AbortController of the recording or match in progress
  const picker = useRef(null);
  const busy = ["requesting", "listening", "matching", "waking"].includes(state.view);

  useEffect(() => {
    // Also wakes a sleeping backend while the visitor is still reading.
    const leaving = new AbortController();
    withWake((signal) => listSongs({ signal }), { signal: leaving.signal }).then(
      (body) => setSongs(body.songs),
      () => {},
    );
    return () => {
      leaving.abort();
      attempt.current?.abort();
    };
  }, []);

  /** Run one attempt; Cancel aborts it, and whatever it was doing is ignored from then on. */
  async function run(work) {
    const controller = new AbortController();
    const { signal } = controller;
    attempt.current = controller;
    const send = (event) => signal.aborted || dispatch(event);
    try {
      await work(signal, send);
    } catch (error) {
      send({ type: "failed", error });
    }
  }

  function cancel() {
    attempt.current?.abort();
    dispatch({ type: "cancel" });
  }

  async function match(clip, signal, send) {
    if (clip.size > MAX_CLIP_BYTES) throw new ApiError(413, "That file is over 10 MB.");
    const response = await withWake((given) => matchAudio(clip, { signal: given }), {
      signal,
      onWaking: () => send({ type: "waking" }),
    });
    send({ type: "matched", response });
  }

  const listen = () =>
    run(async (signal, send) => {
      send({ type: "listen" });
      const clip = await recordClip({
        seconds: RECORD_SECONDS,
        signal,
        onStart: (seconds) => send({ type: "recordingStarted", seconds }),
        onTick: (secondsLeft) => send({ type: "tick", secondsLeft }),
      });
      send({ type: "recorded" });
      await match(clip, signal, send);
    });

  function choose(file) {
    if (!file || busy) return;
    run(async (signal, send) => {
      send({ type: "fileChosen" });
      await match(file, signal, send);
    });
  }

  const chooseButton = (className, label) => (
    <button type="button" className={`btn ${className}`} onClick={() => picker.current.click()}>
      <UploadSimpleIcon size={16} aria-hidden />{label}
    </button>
  );

  const again = (
    <div className="mt-6 flex flex-col items-center gap-2">
      <button type="button" className="btn button-md" onClick={listen} autoFocus>
        <MicrophoneIcon size={16} aria-hidden />Listen again
      </button>
      {chooseButton("btn-text button-sm", "or choose an audio file")}
    </div>
  );

  const micBlocked = state.view === "error" && state.kind === "micBlocked";
  const problem = state.view === "error" && ERRORS[state.kind];
  const { matches, query_hashes: queryHashes } = state.response ?? {};

  return (
    <Shell
      onDragOver={(event) => event.preventDefault()}
      onDrop={(event) => {
        event.preventDefault();
        choose(event.dataTransfer.files[0]);
      }}
      footer={
        <div className="text-center">
          {songs && <CatalogueList songs={songs} />}
          <p className="caption-5 mt-2 text-muted">
            Clips are sent to the server for matching and deleted right after.
          </p>
        </div>
      }
    >
      <p className="sr-only" role="status">{announce(state)}</p>
      <input
        ref={picker}
        type="file"
        accept="audio/*"
        hidden
        onChange={(event) => {
          choose(event.target.files[0]);
          event.target.value = "";
        }}
      />

      {(["idle", "requesting", "listening"].includes(state.view) || micBlocked) && (
        <div className="mt-12 text-center">
          <h1 className="heading-4 hero-text">Play a song.<br />See what it matches.</h1>
          <p className="body-6 mt-3 text-muted">
            Hold your device near the music. TuneSeek ranks the three closest songs in its catalogue.
          </p>
        </div>
      )}

      {["idle", "requesting", "listening"].includes(state.view) && (
        <div className="mt-12 flex flex-col items-center gap-4">
          <ListenControl state={state} onListen={listen} onCancel={cancel} />
          {state.view === "idle" && chooseButton("btn-text button-sm", "or choose an audio file")}
        </div>
      )}

      {micBlocked && (
        <>
          <Notice icon={MicrophoneSlashIcon} title="Microphone is blocked" className="mt-8">
            Allow microphone access in your browser settings, or choose an audio file instead.
          </Notice>
          <div className="mt-6 flex flex-col items-center gap-2">
            {chooseButton("button-md", "Choose an audio file")}
            <button type="button" className="btn btn-text button-sm" onClick={listen}>Try the microphone again</button>
          </div>
        </>
      )}

      {["matching", "waking"].includes(state.view) && (
        <div className="mt-8">
          <h1 className="heading-6">
            {state.view === "waking"
              ? "Waking the server"
              : `Comparing against ${songs ? countSongs(songs.length) : "the catalogue"}`}
          </h1>
          <p className="caption-2 mt-1 mb-3 text-muted">
            {state.view === "waking" ? "This can take up to a minute." : "This takes a few seconds."}
          </p>
          <ResultSkeleton />
          <div className="mt-6 text-center">
            <button type="button" className="btn btn-ghost button-sm" onClick={cancel}>Cancel</button>
          </div>
        </div>
      )}

      {state.view === "result" && (
        <div className="mt-8">
          <h1 className="heading-6">Top matches</h1>
          <p className="caption-2 mt-1 mb-3 text-muted">
            Score counts the fingerprint hashes that line up in time with each song. This clip
            had {queryHashes.toLocaleString()}.
          </p>
          <ResultList matches={matches} emphasise />
          {again}
        </div>
      )}

      {state.view === "notConfident" && (
        <>
          <Notice icon={EarIcon} title="Nothing matched strongly" className="mt-8 mb-4">
            Move closer to the speaker and try again. These were the closest.
          </Notice>
          <ResultList matches={matches} emphasise={false} />
          {again}
        </>
      )}

      {state.view === "nothing" && (
        <>
          <Notice icon={EarIcon} title="No song in the catalogue shares anything with that clip" className="mt-8">
            Try again closer to the speaker.
          </Notice>
          {again}
        </>
      )}

      {problem && (
        <>
          <Notice icon={problem.icon} title={problem.title} className="mt-8">{problem.text ?? state.detail}</Notice>
          {again}
        </>
      )}
    </Shell>
  );
}
