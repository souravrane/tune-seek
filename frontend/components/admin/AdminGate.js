"use client";

import { LockSimpleIcon } from "@phosphor-icons/react";
import { useCallback, useEffect, useState } from "react";
import { verifyAdmin, withWake } from "@/lib/api.mjs";

const STORAGE_KEY = "tuneseek-admin";

export const forgetPassword = () => sessionStorage.removeItem(STORAGE_KEY);

const MESSAGES = {
  401: "Wrong admin password.",
  404: "Admin access is not set up on the server.",
  429: "Too many wrong tries. Wait 15 minutes.",
};

/** Asks for the password, checks it with the backend, and remembers it for this tab only. */
export default function AdminGate({ onUnlock }) {
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(true);
  const [waking, setWaking] = useState(false);
  const [problem, setProblem] = useState(null);

  const check = useCallback(
    async (password) => {
      try {
        // Request headers cannot carry characters beyond Latin 1, so such a password is never right.
        if (/[^\x00-\xff]/.test(password)) throw { status: 401 };
        await withWake((signal) => verifyAdmin(password, { signal }), { onWaking: () => setWaking(true) });
        sessionStorage.setItem(STORAGE_KEY, password);
        onUnlock(password);
      } catch (error) {
        if (error.status === 401) forgetPassword();
        setProblem(MESSAGES[error.status] ?? "The server is not responding. Try again soon.");
        setWaking(false);
        setBusy(false);
      }
    },
    [onUnlock],
  );

  useEffect(() => {
    const saved = sessionStorage.getItem(STORAGE_KEY);
    Promise.resolve().then(() => (saved ? check(saved) : setBusy(false)));
  }, [check]);

  function submit(event) {
    event.preventDefault();
    if (!value) return setProblem("Enter the admin password.");
    setBusy(true);
    setProblem(null);
    check(value);
  }

  return (
    <form onSubmit={submit} className="mt-24 flex flex-col items-center gap-3 text-center" noValidate>
      <LockSimpleIcon size={32} className="text-muted" aria-hidden />
      <h1 className="heading-5">Admin</h1>
      <p className="body-6 text-muted">Enter the admin password to add or remove songs.</p>
      <label className="field mt-3 flex w-full flex-col gap-1 text-left">
        <span className="title-4">Password</span>
        <input
          type="password"
          autoComplete="current-password"
          placeholder="Admin password"
          value={value}
          onChange={(event) => setValue(event.target.value)}
          aria-invalid={Boolean(problem)}
          aria-describedby="gate-message"
        />
      </label>
      <button className="btn button-md w-full" disabled={busy}>{busy ? "Checking" : "Unlock"}</button>
      <p id="gate-message" className="caption-2" role="status">
        {problem ?? (waking ? "Waking the server. This can take up to a minute." : "")}
      </p>
    </form>
  );
}
