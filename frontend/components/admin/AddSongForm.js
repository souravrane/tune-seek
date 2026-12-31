"use client";

import { FileAudioIcon, PlusIcon, StackIcon } from "@phosphor-icons/react";
import { useState } from "react";
import Notice from "@/components/Notice";
import { uploadSong } from "@/lib/api.mjs";
import { songProblem } from "@/lib/song-form.mjs";

const BLANK = { file: null, title: "", artist: "", url: "", image: "" };

const FIELDS = [
  { name: "title", label: "Title" },
  { name: "artist", label: "Artist" },
  { name: "url", label: "Song link", optional: true },
  { name: "image", label: "Cover image link", optional: true },
];

const megabytes = (bytes) => `${(bytes / 1024 / 1024).toFixed(1)} MB`;

export default function AddSongForm({ password, full, onAdded, onLock }) {
  const [song, setSong] = useState(BLANK);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  const set = (name, value) => setSong((current) => ({ ...current, [name]: value }));

  async function submit(event) {
    event.preventDefault();
    const problem = songProblem(song);
    if (problem) return setMessage(problem);
    setBusy(true);
    setMessage("Fingerprinting takes a minute or more on the free server. Keep this page open.");
    try {
      const added = await uploadSong(password, song);
      setSong(BLANK);
      setMessage(`Added "${added.name}"`);
      await onAdded();
    } catch (error) {
      if (error.status === 401) return onLock();
      setMessage(error.detail);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      {full ? (
        <Notice icon={StackIcon} title="The catalogue is full">Remove a song to add another.</Notice>
      ) : (
        <form onSubmit={submit} className="card flex flex-col gap-3 p-4" noValidate>
          <h2 className="title-3">Add a song</h2>
          <label className="motion flex cursor-pointer items-center gap-2 rounded-lg border border-dashed border-border bg-background p-3 focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-accent hover:opacity-80 active:scale-[0.98]">
            <FileAudioIcon size={20} className="shrink-0 text-muted" aria-hidden />
            <span className="caption-1 truncate">{song.file ? song.file.name : "Choose an audio file"}</span>
            {song.file && <span className="caption-5 ml-auto shrink-0 text-muted">{megabytes(song.file.size)}</span>}
            <input
              type="file"
              accept="audio/*"
              className="sr-only"
              disabled={busy}
              onChange={(event) => {
                if (event.target.files[0]) set("file", event.target.files[0]);
                event.target.value = "";
              }}
            />
          </label>
          {FIELDS.map(({ name, label, optional }) => (
            <label key={name} className="field flex flex-col gap-1">
              <span className="title-4">{label} {optional && <span className="text-muted">(optional)</span>}</span>
              <input
                value={song[name]}
                placeholder={optional ? "https://" : undefined}
                onChange={(event) => set(name, event.target.value)}
                disabled={busy}
              />
            </label>
          ))}
          <button className="btn button-md" disabled={busy}>
            <PlusIcon size={16} aria-hidden />{busy ? "Adding song" : "Add song"}
          </button>
        </form>
      )}
      <p className="caption-2 mt-3 text-center empty:hidden" role="status">{message}</p>
    </div>
  );
}
