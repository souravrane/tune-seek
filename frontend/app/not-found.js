import Link from "next/link";
import Shell from "@/components/Shell";

export default function NotFound() {
  return (
    <Shell>
      <div className="mt-24 flex flex-col items-center gap-3 text-center">
        <h1 className="heading-5">Page not found</h1>
        <p className="body-6 text-muted">There is nothing at this address.</p>
        <Link href="/" className="btn button-md mt-3">Go to TuneSeek</Link>
      </div>
    </Shell>
  );
}
