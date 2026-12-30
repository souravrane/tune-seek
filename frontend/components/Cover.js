"use client";

import { MusicNoteIcon } from "@phosphor-icons/react";
import { useState } from "react";

export default function Cover({ image, className = "size-12" }) {
  const [broken, setBroken] = useState(false);
  return (
    <div className={`grid shrink-0 place-items-center overflow-hidden rounded bg-cover-tile text-muted ${className}`}>
      {image && !broken ? (
        // Covers live on arbitrary hosts, which next/image would each need configuring.
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={image}
          alt=""
          referrerPolicy="no-referrer"
          className="size-full object-cover"
          onError={() => setBroken(true)}
        />
      ) : (
        <MusicNoteIcon size={20} aria-hidden />
      )}
    </div>
  );
}
