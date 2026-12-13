"use client";

import SignOutButton from "./components/SignOutButton";


import FeedbackButtons from "./components/FeedbackButtons";

import { useState } from "react";
import type { FormEvent } from "react";

type Finding = {
  severity: "low" | "medium" | "high";
  file: string;
  line: number;
  title: string;
  explanation: string;
  suggested_fix: string;
  evidence: string;
};

type Review = {
  mode: string;
  model?: string | null;
  files_processed: number;
  changed_lines: number;
  review: { summary: string; findings: Finding[] };
  usage: { input_tokens: number | null; output_tokens: number | null };
  latency_seconds?: number;
};

type Job = {
  job_id: string;
  status: string;
  result?: Review;
  error?: string;
};

async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`/api/backend/${path}`, {
    ...options,
    cache: "no-store",
    signal: AbortSignal.timeout(35000),
  });
  const body = await response.json();
  if (!response.ok) {
    throw new Error(
      typeof body.detail === "string"
        ? body.detail
        : "Request failed. Check the API logs.",
    );
  }
  return body as T;
}


function waitForReview(
  jobId: string,
  onStatus: (status: string) => void,
): Promise<Review> {
  return new Promise((resolve, reject) => {
    const stream = new EventSource(`/api/backend/reviews/${jobId}/events`);
    const timer = setTimeout(() => {
      close();
      reject(new Error("Progress timed out. The job may still be running."));
    }, 190000);

    function close() {
      clearTimeout(timer);
      stream.close();
    }

    stream.addEventListener("status", (event: MessageEvent) => {
      try {
        const data = JSON.parse(event.data);
        onStatus(data.status === "queued" ? "Waiting for worker" : data.status);
      } catch {
        close();
        reject(new Error("Invalid progress event."));
      }
    });

    stream.addEventListener("complete", (event: MessageEvent) => {
      close();
      try {
        resolve(JSON.parse(event.data) as Review);
      } catch {
        reject(new Error("Invalid review result."));
      }
    });

    stream.addEventListener("review_error", (event: MessageEvent) => {
      close();
      try {
        reject(new Error(JSON.parse(event.data).message));
      } catch {
        reject(new Error("Review failed."));
      }
    });

    stream.onerror = () => {
      close();
      reject(new Error(
        "Progress connection closed. The job may still be running; check the worker.",
      ));
    };
  });
}

export default function Home() {
  const [file, setFile] = useState<File | null>(null);
  const [sourceType, setSourceType] = useState<"file" | "github">("file");
  const [prUrl, setPrUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("Ready for a diff");
  const [error, setError] = useState("");
  const [jobId, setJobId] = useState("");
  const [result, setResult] = useState<Review | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    if (sourceType === "file" && !file) return;
    if (sourceType === "github" && !prUrl.trim()) return;

    if (sourceType === "file" && file && !/\.(diff|patch)$/i.test(file.name)) {
      setError("Choose a .diff or .patch file.");
      return;
    }
    if (sourceType === "file" && file && file.size > 1_000_000) {
      setError("The upload limit is 1 MB.");
      return;
    }

    setBusy(true);
    setError("");
    setResult(null);
    setJobId("");

    try {
      let upload: { upload_id: string };

      if (sourceType === "github") {
        setStatus("Importing GitHub PR");
        upload = await api<{ upload_id: string }>("imports/github", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ url: prUrl.trim() }),
        });
      } else {
        if (!file) throw new Error("Choose a diff file.");
        setStatus("Uploading diff");
        const form = new FormData();
        form.append("file", file);
        upload = await api<{ upload_id: string }>("uploads", {
          method: "POST",
          body: form,
        });
      }

      setStatus("Queueing review");
      const created = await api<{ job_id: string; mode: string }>("reviews", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ upload_id: upload.upload_id }),
      });
      setJobId(created.job_id);

      const reviewed = await waitForReview(created.job_id, setStatus);
      setResult(reviewed);
      setStatus("Review complete");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
      setStatus("Needs attention");
    } finally {
      setBusy(false);
    }
  }

  function download() {
    if (!result) return;
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(result, null, 2)], {
        type: "application/json",
      }),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = `reviewforge-${jobId}.json`;
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <main className="shell">
      <header className="topbar">
        <a className="brand" href="/">ReviewForge<span> / code intelligence</span></a>
        <a className="tag" href="/history">Review history →</a>
        <a className="tag" href="/usage">Usage →</a>
        <SignOutButton />
      </header>

      <section className="intro">
        <p className="eyebrow">A second look at your changes</p>
        <h1>Review the diff.<br />Inspect the evidence.</h1>
        <p className="subtitle">
          Upload a patch or import a public GitHub PR to get focused findings
          with verified file and line references.
        </p>
      </section>

      <section className="workspace">
        <form className="panel upload" onSubmit={submit}>
          <p className="eyebrow">01 / Upload changes</p>
          <h2>Start a review</h2>
          <label className="source-picker">
            Review source
            <select
              value={sourceType}
              disabled={busy}
              onChange={(event) => {
                setSourceType(event.target.value as "file" | "github");
                setError("");
              }}
            >
              <option value="file">Upload a diff file</option>
              <option value="github">Public GitHub pull request</option>
            </select>
          </label>

          {sourceType === "github" ? (
            <label className="source-picker">
              GitHub pull request URL
              <input
                type="url"
                required
                maxLength={500}
                value={prUrl}
                disabled={busy}
                onChange={(event) => setPrUrl(event.target.value)}
                placeholder="https://github.com/owner/repo/pull/123"
              />
              <span className="note">
                Public PRs only · text diff up to 40 KB
              </span>
            </label>
          ) : (
          <label className="filebox">
            <strong>{file?.name || "Choose a diff or patch"}</strong>
            <span>Unified text diff · up to 1 MB</span>
            <input
              type="file"
              accept=".diff,.patch"
              disabled={busy}
              onChange={(event) => setFile(event.target.files?.[0] || null)}
              aria-label="Choose diff or patch file"
            />
          </label>
          )}
          <p className="note">
            In Gemini mode, your diff is sent to the configured Gemini API.
            AI review currently supports up to 40 KB.
          </p>
          <button className="primary" disabled={busy || (sourceType === "file" ? !file : !prUrl.trim())} type="submit">
            {busy ? "Review in progress…" : "Review changes →"}
          </button>
          <div className="status" role="status" aria-live="polite">
            <span className={busy ? "dot active" : "dot"} />
            {status}
          </div>
          {jobId && <p className="job">Job: {jobId}</p>}
          {error && <p className="error" role="alert">{error}</p>}
        </form>

        <section className="results" aria-live="polite">
          {!result ? (
            <div className="panel empty">
              <p className="eyebrow">02 / Review findings</p>
              <h2>Your review will appear here</h2>
              <p>
                Findings include the changed line, an explanation, and a
                suggested fix. Unsupported citations are rejected by the API.
              </p>
            </div>
          ) : (
            <>
              <div className="panel summary">
                <div className="resulthead">
                  <span className="tag">
                    {result.mode === "mock" ? "Mock · no AI analysis" : result.model}
                  </span>
                  <button className="secondary" onClick={download}>
                    Download JSON
                  </button>
                </div>
                <h2>{result.review.findings.length} finding(s)</h2>
                <p>{result.review.summary}</p>
                <div className="metrics">
                  <span><strong>{result.files_processed}</strong> files</span>
                  <span><strong>{result.usage.input_tokens ?? "—"}</strong> input tokens</span>
                  <span><strong>{result.usage.output_tokens ?? "—"}</strong> output tokens</span>
                  <span><strong>{result.latency_seconds ?? "—"}</strong> seconds</span>
                </div>
              </div>
              {result.review.findings.map((finding, index) => (
                <article className="panel finding" key={`${finding.file}-${finding.line}-${index}`}>
                  <div className="findinghead">
                    <span className={`severity ${finding.severity}`}>{finding.severity}</span>
                    <code>{finding.file}:{finding.line}</code>
                  </div>
                  <h3>{finding.title}</h3>
                  <p>{finding.explanation}</p>
                  <pre><code>{finding.evidence}</code></pre>
                  <p className="fix"><strong>Suggested fix</strong><br />{finding.suggested_fix}</p>
                  <FeedbackButtons key={`${jobId}-${index}`} jobId={jobId} findingIndex={index} />
                </article>
              ))}
              {result.review.findings.length === 0 && (
                <p className="note">No findings were returned. This is not a guarantee that the code is defect-free.</p>
              )}
            </>
          )}
        </section>
      </section>
      <footer>Review suggestions require developer judgment. Citation validation checks location and quoted text.</footer>
    </main>
  );
}
