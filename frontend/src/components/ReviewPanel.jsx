import { useState } from "react";
import Markdown from "../lib/markdown.jsx";
import { SEVERITY, countBySeverity, flattenFindings, stepStates } from "../lib/format.js";
import { Button, Spinner } from "./ui.jsx";

const DOT = { done: "bg-ok", now: "bg-acc animate-pulse", skipped: "bg-mute/40", todo: "bg-line" };

function Progress({ review, running }) {
  const steps = stepStates(review ? review.status : "running", review ? review.steps : [], running);
  return (
    <ol className="flex flex-wrap gap-x-5 gap-y-2" aria-label="Workflow progress">
      {steps.map((s, i) => (
        <li key={s.id} data-state={s.state} className="flex items-center gap-2 text-xs text-mute">
          <span className={`h-2.5 w-2.5 rounded-full ${DOT[s.state]}`} aria-hidden="true" />
          {i + 1}. {s.label}
        </li>
      ))}
    </ol>
  );
}

function Finding({ finding, onOpenFile }) {
  const sev = SEVERITY[finding.severity] || SEVERITY.low;
  return (
    <li className="rounded-lg border border-line bg-panel p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className={`rounded px-2 py-0.5 text-[11px] font-bold ${sev.badge}`}>{sev.label}</span>
        <span className="text-sm font-semibold">{finding.title}</span>
      </div>
      <button
        type="button"
        onClick={() => onOpenFile(finding.file)}
        className="mt-1 font-mono text-xs text-acc hover:underline"
      >
        {finding.file}
        {finding.line ? `:${finding.line}` : ""}
      </button>
      <p className="mt-2 text-sm text-slate-300">{finding.explanation}</p>
      <p className="mt-1 text-sm text-mute">
        <span className="text-slate-300">Suggestion: </span>
        {finding.suggestion}
      </p>
    </li>
  );
}

export default function ReviewPanel({ review, running, deciding, disabled, onStart, onDecide, onOpenFile, onDownload }) {
  const [note, setNote] = useState("");
  const findings = review ? flattenFindings(review.file_reviews) : [];
  const counts = review ? countBySeverity(review.file_reviews) : null;
  const improvements = (review && review.plan && review.plan.improvements) || [];

  return (
    <section aria-label="Code review" className="space-y-4 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold">Code review</h2>
          <p className="text-xs text-mute">Analysis → review → suggestions → your approval → report. Read-only.</p>
        </div>
        <Button onClick={onStart} disabled={disabled || running || deciding}>
          {review ? "Run again" : "Start review"}
        </Button>
      </div>

      {(review || running) && <Progress review={review} running={running || deciding} />}

      {running && <Spinner label="Analysing and reviewing the code. This can take a minute…" />}

      {!review && !running && (
        <p className="text-sm text-mute">
          {disabled ? "Connect to a project first." : "Start a review to get findings and a report. Your files are never modified."}
        </p>
      )}

      {review && !running && (
        <>
          {review.analysis && (
            <div className="rounded-lg border border-line bg-panel p-3 text-sm">
              <div className="mb-1 text-xs font-semibold uppercase tracking-wider text-mute">Project analysis</div>
              <p>{review.analysis.purpose}</p>
              {review.analysis.tech_stack.length > 0 && (
                <p className="mt-2 text-mute">Tech: {review.analysis.tech_stack.join(", ")}</p>
              )}
            </div>
          )}

          {counts && (
            <div className="flex gap-2 text-xs">
              {["high", "medium", "low"].map((level) => (
                <span key={level} className={`rounded px-2 py-1 font-semibold ${SEVERITY[level].badge}`}>
                  {counts[level]} {SEVERITY[level].label.toLowerCase()}
                </span>
              ))}
            </div>
          )}

          {findings.length > 0 ? (
            <ul className="space-y-2" aria-label="Findings">
              {findings.map((f, i) => (
                <Finding key={`${f.file}-${f.line}-${i}`} finding={f} onOpenFile={onOpenFile} />
              ))}
            </ul>
          ) : (
            <p className="text-sm text-mute">No findings were reported.</p>
          )}

          {review.review_errors.length > 0 && (
            <p className="rounded-lg border border-med/40 bg-med/10 p-3 text-sm text-med">
              {review.review_errors.length} file(s) could not be reviewed: {review.review_errors.map((e) => e.path).join(", ")}
            </p>
          )}

          {improvements.length > 0 && (
            <div>
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-mute">Proposed improvements</h3>
              <ol className="list-decimal space-y-2 pl-5 text-sm">
                {improvements.map((imp, i) => (
                  <li key={i}>
                    <span className="font-semibold">{imp.title}</span>{" "}
                    <span className="rounded bg-panel2 px-1.5 py-0.5 text-[11px] text-mute">{imp.effort}</span>
                    <div className="text-mute">{imp.rationale}</div>
                  </li>
                ))}
              </ol>
            </div>
          )}

          {review.status === "awaiting_approval" && (
            <div className="space-y-3 rounded-lg border border-acc/50 bg-acc/10 p-4" aria-label="Human approval">
              <div className="text-sm font-semibold">Your approval is needed</div>
              <p className="text-sm text-slate-300">
                Approving only creates the final report. Nothing has been changed in your repository, and nothing will be
                changed without a separate request from you.
              </p>
              <input
                value={note}
                onChange={(e) => setNote(e.target.value)}
                maxLength={500}
                placeholder="Optional note for the report"
                aria-label="Optional note"
                className="w-full rounded-lg border border-line bg-canvas px-3 py-2 text-sm placeholder:text-mute"
              />
              <div className="flex gap-2">
                <Button onClick={() => onDecide(true, note)} disabled={deciding}>
                  {deciding ? "Working…" : "Approve & create report"}
                </Button>
                <Button variant="danger" onClick={() => onDecide(false, note)} disabled={deciding}>
                  Reject
                </Button>
              </div>
            </div>
          )}

          {review.status === "rejected" && (
            <p className="rounded-lg border border-line bg-panel p-3 text-sm text-slate-300">
              Rejected. No report was created and nothing was changed.
            </p>
          )}

          {review.status === "completed" && review.report && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-mute">Final report</h3>
                <Button variant="ghost" onClick={onDownload} className="!px-3 !py-1 !text-xs">
                  Download .md
                </Button>
              </div>
              <div className="rounded-lg border border-line bg-panel p-4">
                <Markdown text={review.report} />
              </div>
            </div>
          )}
        </>
      )}
    </section>
  );
}
