"use client";

import { useState } from "react";

export default function SignOutButton() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function signOut() {
    if (busy) return;
    setBusy(true);
    setError("");

    try {
      const response = await fetch("/api/auth/logout", {
        method: "POST",
        signal: AbortSignal.timeout(20000),
      });
      if (!response.ok) {
        throw new Error("Could not sign out. Please try again.");
      }
      window.location.replace("/login");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign out failed.");
      setBusy(false);
    }
  }

  return (
    <div>
      <button
        type="button"
        className="secondary"
        disabled={busy}
        onClick={signOut}
      >
        {busy ? "Signing out…" : "Sign out"}
      </button>
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  );
}
