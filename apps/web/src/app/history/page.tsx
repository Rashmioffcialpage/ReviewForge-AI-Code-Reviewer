"use client";

import SignOutButton from "../components/SignOutButton";


import Link from "next/link";
import { useEffect, useState } from "react";

type HistoryItem = {
  job_id: string;
  mode: string;
  model: string | null;
  created_at: string;
  summary: string | null;
};

type SavedReview = {
  mode: string;
  model?: string | null;
  review: {
    summary: string;
    findings: {
      severity: string;
      file: string;
      line: number;
      title: string;
      explanation: string;
      evidence: string;
      suggested_fix: string;
    }[];
  };
};

async function readApi(path: string) {
  const response = await fetch(`/api/backend/${path}`, {
    cache: "no-store",
    signal: AbortSignal.timeout(15000),
  });
  const body = await response.json();
  if (!response.ok) {
    throw new Error(
      typeof body.detail === "string"
        ? body.detail
        : "Could not load saved reviews.",
    );
  }
  return body;
}

export default function HistoryPage() {
  const [items, setItems] = useState<HistoryItem[]>([]);
  const [selected, setSelected] = useState<SavedReview | null>(null);
  const [loading, setLoading] = useState(true);
  const [opening, setOpening] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    readApi("history")
      .then((body) => {
        if (active) setItems(body.reviews);
      })
      .catch((err) => {
        if (active) setError(
          err instanceof Error ? err.message : "Could not load history.",
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, []);

  async function openReview(jobId: string) {
    setOpening(true);
    setError("");
    setSelected(null);
    try {
      const body = await readApi(`reviews/${jobId}`);
      if (body.status !== "finished" || !body.result) {
        throw new Error("This review has no completed result.");
      }
      setSelected(body.result);
      requestAnimationFrame(() => {
        document.getElementById("saved-review-result")?.scrollIntoView({
          behavior: "smooth",
          block: "start",
        });
      });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not open review.",
      );
    } finally {
      setOpening(false);
    }
  }

  return (
    <main className="shell">
      <header className="topbar">
        <Link className="brand" href="/">ReviewForge</Link>
        <Link href="/">New review →</Link>
        <SignOutButton />
      </header>

      <section className="intro">
        <p className="eyebrow">Your saved results</p>
        <h1>Review history.</h1>
        <p className="subtitle">
          Reopen completed reviews without running the model again.
        </p>
      </section>

      {error && <p className="error" role="alert">{error}</p>}

      <section className="workspace">
        <div className="panel">
          <h2>Recent reviews</h2>
          {loading && <p role="status">Loading history…</p>}
          {!loading && !error && items.length === 0 && (
            <p>No completed reviews saved yet.</p>
          )}
          {items.map((item) => (
            <article key={item.job_id} className="history-item">
              <span className="tag">
                {item.mode === "mock" ? "Mock" : item.model || item.mode}
              </span>
              <p>{item.summary || "Completed review"}</p>
              <p className="note">
                {new Date(item.created_at).toLocaleString()}
              </p>
              <a
                className="secondary"
                href={`/history/${item.job_id}`}
                style={{ display: "inline-block", textDecoration: "none" }}
              >
                Open saved review
              </a>
            </article>
          ))}
        </div>

        <section id="saved-review-result" className="results" aria-live="polite" style={{ scrollMarginTop: 24 }}>
          {opening && <p role="status">Opening saved review…</p>}
          {!opening && !selected && (
            <div className="panel">
              <h2>Select a review</h2>
              <p>Choose a completed review from the list.</p>
            </div>
          )}
          {selected && (
            <>
              <div className="panel">
                <h2>{selected.review.findings.length} finding(s)</h2>
                <p>{selected.review.summary}</p>
                <p className="note">Loaded from saved history.</p>
              </div>
              {selected.review.findings.map((finding, index) => (
                <article className="panel finding" key={index}>
                  <div className="findinghead">
                    <span className={`severity ${finding.severity}`}>
                      {finding.severity}
                    </span>
                    <code>{finding.file}:{finding.line}</code>
                  </div>
                  <h3>{finding.title}</h3>
                  <p>{finding.explanation}</p>
                  <pre><code>{finding.evidence}</code></pre>
                  <p className="fix">
                    <strong>Suggested fix</strong><br />
                    {finding.suggested_fix}
                  </p>
                </article>
              ))}
            </>
          )}
        </section>
      </section>
    </main>
  );
}
