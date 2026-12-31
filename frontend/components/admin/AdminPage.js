"use client";

import { WarningIcon } from "@phosphor-icons/react";
import { useCallback, useEffect, useState } from "react";
import Notice from "@/components/Notice";
import Shell from "@/components/Shell";
import { listSongs, withWake } from "@/lib/api.mjs";
import AddSongForm from "./AddSongForm";
import AdminGate, { forgetPassword } from "./AdminGate";
import SongList from "./SongList";

export default function AdminPage() {
  const [password, setPassword] = useState(null);
  return (
    <Shell>
      {password === null ? (
        <AdminGate onUnlock={setPassword} />
      ) : (
        <Catalogue
          password={password}
          onLock={() => {
            forgetPassword();
            setPassword(null);
          }}
        />
      )}
    </Shell>
  );
}

function Catalogue({ password, onLock }) {
  const [catalogue, setCatalogue] = useState(null);
  const [failed, setFailed] = useState(false);

  const refresh = useCallback(
    () =>
      withWake((signal) => listSongs({ signal })).then(
        (body) => {
          setCatalogue(body);
          setFailed(false);
        },
        () => setFailed(true),
      ),
    [],
  );
  useEffect(() => {
    refresh();
  }, [refresh]);

  if (failed) {
    return (
      <>
        <Notice icon={WarningIcon} title="The catalogue did not load" className="mt-8">
          The server is not responding. Check your connection and try again.
        </Notice>
        <div className="mt-6 text-center">
          <button type="button" className="btn button-md" onClick={refresh}>Try again</button>
        </div>
      </>
    );
  }

  if (!catalogue) {
    return (
      <div className="mt-6 flex flex-col gap-6" role="status" aria-label="Loading the catalogue">
        <div className="skeleton h-8" />
        <div className="skeleton h-96" />
      </div>
    );
  }

  const { songs, max_songs: maxSongs } = catalogue;
  return (
    <div className="mt-6 flex flex-col gap-6">
      <div>
        <div className="flex items-baseline justify-between">
          <h1 className="heading-6">Catalogue</h1>
          <span className="caption-1 text-muted">
            <span className="font-mono">{songs.length}</span> of <span className="font-mono">{maxSongs}</span> songs
          </span>
        </div>
        <div className="bar mt-2" aria-hidden>
          <span className="bg-accent" style={{ transform: `scaleX(${Math.min(1, songs.length / maxSongs)})` }} />
        </div>
      </div>
      <AddSongForm password={password} full={songs.length >= maxSongs} onAdded={refresh} onLock={onLock} />
      <SongList songs={songs} password={password} onRemoved={refresh} onLock={onLock} />
    </div>
  );
}
