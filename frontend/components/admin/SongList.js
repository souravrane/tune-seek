"use client";

import { TrashIcon } from "@phosphor-icons/react";
import { useState } from "react";
import Cover from "@/components/Cover";
import { deleteSong } from "@/lib/api.mjs";

export default function SongList({ songs, password, onRemoved, onLock }) {
  const [confirming, setConfirming] = useState(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");

  async function remove(song) {
    setBusy(true);
    setProblem("");
    try {
      await deleteSong(password, song.id);
      await onRemoved();
    } catch (error) {
      if (error.status === 401) return onLock();
      if (error.status === 404) await onRemoved(); // already gone, perhaps from another tab
      else setProblem(error.detail);
    } finally {
      setBusy(false);
      setConfirming(null);
    }
  }

  if (songs.length === 0) {
    return <p className="caption-2 text-center text-muted">No songs yet. Add the first one above.</p>;
  }
  return (
    <div>
      <ul className="flex flex-col gap-2">
        {songs.map((song) => (
          <li key={song.id} className="card flex items-center gap-3 rounded-xl p-2">
            <Cover image={song.image} className="size-10" />
            <div className="min-w-0 flex-1">
              <p className="title-4 truncate">{song.name}</p>
              <p className="caption-5 truncate text-muted">{song.artist}</p>
            </div>
            {confirming === song.id ? (
              <div className="flex gap-2">
                <button type="button" className="btn button-sm" disabled={busy} onClick={() => remove(song)}>
                  Remove<span className="sr-only"> {song.name}</span>
                </button>
                <button type="button" className="btn btn-ghost button-sm" disabled={busy} autoFocus onClick={() => setConfirming(null)}>
                  Cancel
                </button>
              </div>
            ) : (
              <button
                type="button"
                aria-label={`Remove ${song.name}`}
                className="link size-8 justify-center rounded-lg text-muted"
                disabled={busy}
                onClick={() => setConfirming(song.id)}
              >
                <TrashIcon size={16} aria-hidden />
              </button>
            )}
          </li>
        ))}
      </ul>
      <p className="caption-2 mt-3 text-center empty:hidden" role="status">{problem}</p>
    </div>
  );
}
