"use client";

import { useState } from "react";

export default function FeedbackButtons({
  jobId,
  findingIndex,
}: {
  jobId: string;
  findingIndex: number;
}) {
  const [saved, setSaved] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function rate(helpful: boolean) {
    setBusy(true);
    setError("");

    try {
      const response = await fetch(
        `/api/backend/reviews/${jobId}/feedback`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            finding_index: findingIndex,
            helpful,
          }),
          signal: AbortSignal.timeout(10000),
        },
      );
      if (!response.ok) {
        throw new Error("Could not save feedback. Check the API.");
      }
      setSaved(helpful);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Feedback failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="feedback">
      <span>Was this finding useful?</span>
      <div className="feedback-actions">
        <button
          type="button"
          className="secondary"
          disabled={busy}
          aria-pressed={saved === true}
          onClick={() => rate(true)}
        >
          Helpful
        </button>
        <button
          type="button"
          className="secondary"
          disabled={busy}
          aria-pressed={saved === false}
          onClick={() => rate(false)}
        >
          Not helpful
        </button>
      </div>
      <small role="status">
        {busy ? "Saving…" : saved !== null ? "Feedback saved" : ""}
      </small>
      {error && <p role="alert" className="error">{error}</p>}
    </div>
  );
}
