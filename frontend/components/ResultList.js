import { ArrowUpRightIcon } from "@phosphor-icons/react";
import { barScale } from "@/lib/listen-state.mjs";
import Cover from "./Cover";

const ROW = "card grid grid-cols-[16px_48px_1fr_auto] items-center gap-3 p-3";

export default function ResultList({ matches, emphasise }) {
  return (
    <ol className="flex flex-col gap-2">
      {matches.map((match, index) => {
        const best = emphasise && index === 0;
        return (
          <li key={match.id} className={`${ROW} ${best ? "border-accent" : ""}`}>
            <span className="caption-3 text-center text-muted">{index + 1}</span>
            <Cover image={match.image} />
            <div className="min-w-0">
              {best && <span className="caption-3 mb-1 inline-block rounded bg-accent px-1 py-0.5 text-[#0a0a0a]">Best match</span>}
              <p className="title-3 truncate">{match.name}</p>
              <p className="caption-2 truncate text-muted">{match.artist}</p>
              {best && match.url && (
                <a href={match.url} target="_blank" rel="noopener noreferrer" className="link caption-1 mt-1">
                  Open song<ArrowUpRightIcon size={16} aria-hidden />
                </a>
              )}
            </div>
            <span className={`font-mono text-lg font-medium ${emphasise ? "" : "text-muted"}`}>
              <span className="sr-only">Score </span>{match.score}
            </span>
            <div className="bar col-span-2 col-start-3" aria-hidden>
              <span
                className={emphasise ? "bg-accent" : "bg-muted"}
                style={{ transform: `scaleX(${barScale(match.score, matches[0].score)})` }}
              />
            </div>
          </li>
        );
      })}
    </ol>
  );
}

export function ResultSkeleton() {
  return (
    <div className="flex flex-col gap-2" aria-hidden>
      {["70%", "55%", "62%"].map((width) => (
        <div key={width} className={ROW}>
          <span />
          <div className="skeleton size-12" />
          <div className="flex flex-col gap-2">
            <div className="skeleton h-3" style={{ width }} />
            <div className="skeleton h-3 w-2/5" />
          </div>
          <div className="skeleton h-3 w-8" />
          <div className="skeleton col-span-2 col-start-3 h-1" />
        </div>
      ))}
    </div>
  );
}
