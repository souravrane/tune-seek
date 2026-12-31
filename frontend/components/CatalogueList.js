import { CaretDownIcon } from "@phosphor-icons/react";
import { useState } from "react";
import { countSongs } from "@/lib/listen-state.mjs";
import Cover from "./Cover";

/** "N songs in the catalogue", opening to show what the app can recognise. */
export default function CatalogueList({ songs }) {
  const [open, setOpen] = useState(false);
  if (songs.length === 0) return <p className="caption-1 text-muted">The catalogue is empty</p>;
  return (
    <>
      <button type="button" className="link caption-1 text-muted" aria-expanded={open} onClick={() => setOpen(!open)}>
        {countSongs(songs.length)} in the catalogue
        <CaretDownIcon size={16} className={`motion ${open ? "rotate-180" : ""}`} aria-hidden />
      </button>
      {open && (
        <ul className="mt-4 flex flex-col gap-2 text-left">
          {songs.map((song) => (
            <li key={song.id} className="card flex items-center gap-3 rounded-xl p-2">
              <Cover image={song.image} className="size-10" />
              <div className="min-w-0">
                <p className="title-4 truncate">{song.name}</p>
                <p className="caption-5 truncate text-muted">{song.artist}</p>
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
