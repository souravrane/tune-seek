import { MusicNotesIcon } from "@phosphor-icons/react/dist/ssr";

/** The single centred column every page sits in. */
export default function Shell({ children, footer, ...props }) {
  return (
    <div className="min-h-dvh" {...props}>
      <div className="mx-auto flex min-h-dvh max-w-md flex-col p-6">
        <header className="title-3 flex items-center gap-2">
          <MusicNotesIcon weight="fill" size={20} className="text-accent" aria-hidden />
          TuneSeek
        </header>
        <main>{children}</main>
        {footer && <footer className="mt-auto pt-8">{footer}</footer>}
      </div>
    </div>
  );
}
