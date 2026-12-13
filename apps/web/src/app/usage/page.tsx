"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import SignOutButton from "../components/SignOutButton";

type Usage = {
  quota_day_utc: string;
  daily_submissions: Record<string, {
    limit: number;
    used: number;
    remaining: number;
  }>;
  completed_review_usage_all_time: {
    completed_reviews: number;
    reported_input_tokens: number;
    reported_output_tokens: number;
    reviews_with_missing_usage: number;
  };
  note: string;
};

export default function UsagePage() {
  const [data, setData] = useState<Usage | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/api/backend/usage", {
        cache: "no-store",
        signal: AbortSignal.timeout(15000),
      });
      if (response.status === 401) {
        window.location.replace("/login");
        return;
      }
      const body = await response.json();
      if (!response.ok) {
        throw new Error(body.detail || "Could not load usage.");
      }
      setData(body);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load usage.");
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <main className="shell">
      <header className="topbar">
        <Link className="brand" href="/">ReviewForge</Link>
        <Link href="/history">Review history</Link>
        <SignOutButton />
      </header>

      <section className="intro">
        <p className="eyebrow">Your account</p>
        <h1>Review usage.</h1>
        <p className="subtitle">
          Daily submission limits and recorded usage from completed reviews.
        </p>
      </section>

      <button className="secondary" disabled={busy} onClick={load}>
        {busy ? "Loading…" : "Refresh usage"}
      </button>

      {error && <p className="error" role="alert">{error}</p>}

      {data && (
        <section className="results" style={{ marginTop: 24 }}>
          <div className="panel">
            <h2>Daily submissions</h2>
            <p className="note">
              UTC date: {data.quota_day_utc}. Limits reset at midnight UTC.
            </p>
            {Object.entries(data.daily_submissions).map(([mode, quota]) => (
              <div className="history-item" key={mode}>
                <h3>{mode === "gemini" ? "Gemini reviews" : "Mock reviews"}</h3>
                <p>
                  <strong>{quota.remaining}</strong> remaining ·{" "}
                  {quota.used} of {quota.limit} used
                </p>
                <progress
                  value={Math.min(quota.used, quota.limit)}
                  max={quota.limit}
                  aria-label={`${mode} daily submissions used`}
                  style={{ width: "100%" }}
                />
              </div>
            ))}
          </div>

          <div className="panel">
            <h2>Completed reviews · all time</h2>
            <div className="metrics">
              <span>
                <strong>
                  {data.completed_review_usage_all_time.completed_reviews.toLocaleString()}
                </strong>
                completed reviews
              </span>
              <span>
                <strong>
                  {data.completed_review_usage_all_time.reported_input_tokens.toLocaleString()}
                </strong>
                reported input tokens
              </span>
              <span>
                <strong>
                  {data.completed_review_usage_all_time.reported_output_tokens.toLocaleString()}
                </strong>
                reported output tokens
              </span>
            </div>
            <p className="note">
              Reviews with missing token usage:{" "}
              {data.completed_review_usage_all_time.reviews_with_missing_usage}
            </p>
          </div>

          <p className="note">
            {data.note} These limits do not represent a dollar spending cap.
          </p>
        </section>
      )}
    </main>
  );
}
