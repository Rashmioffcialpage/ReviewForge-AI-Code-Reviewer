import SignOutButton from "../../components/SignOutButton";
import { cookies } from "next/headers";
import Link from "next/link";

type Review = {
  model?: string | null;
  mode: string;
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

export default async function SavedReviewPage({
  params,
}: {
  params: Promise<{ jobId: string }>;
}) {
  const { jobId } = await params;
  const session = (await cookies()).get("reviewforge_session")?.value;
  let result: Review | null = null;
  let error = "";

  try {
    if (!/^[0-9a-f-]{36}$/.test(jobId)) {
      throw new Error("Invalid review ID.");
    }

    const response = await fetch(
      `${process.env.BACKEND_URL || "http://127.0.0.1:8020"}/reviews/${jobId}`,
      {
        cache: "no-store",
        headers: session ? { Authorization: `Bearer ${session}` } : {},
        signal: AbortSignal.timeout(15000),
      },
    );

    if (!response.ok) {
      throw new Error("Could not load this saved review.");
    }

    const body = await response.json();
    if (body.status !== "finished" || !body.result) {
      throw new Error("This review has no completed result.");
    }
    result = body.result;
  } catch (err) {
    error = err instanceof Error ? err.message : "Could not load review.";
  }

  return (
    <main className="shell">
      <header className="topbar">
        <Link className="brand" href="/">ReviewForge</Link>
        <Link href="/history">← Review history</Link>
        <SignOutButton />
      </header>

      <section className="intro">
        <p className="eyebrow">Saved review</p>
        <h1>Review details.</h1>
        <p className="note">Job: {jobId}</p>
      </section>

      {error && <p className="error" role="alert">{error}</p>}

      {result && (
        <section className="results">
          <div className="panel">
            <span className="tag">
              {result.mode === "mock" ? "Mock · no AI analysis" : result.model}
            </span>
            <h2>{result.review.findings.length} finding(s)</h2>
            <p>{result.review.summary}</p>
            <p className="note">
              Loaded from saved history. No new model request was made.
            </p>
          </div>

          {result.review.findings.map((finding, index) => (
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

          {result.review.findings.length === 0 && (
            <p className="note">
              No findings were returned. This does not guarantee defect-free code.
            </p>
          )}
        </section>
      )}
    </main>
  );
}
