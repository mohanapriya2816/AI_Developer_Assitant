import { Button, ErrorBanner, Spinner } from "./ui.jsx";

const MAX_LINES_SHOWN = 3000;

export default function CodeViewer({ file, loading, error, flagged = [], explaining, onExplain }) {
  const flaggedSet = new Set(flagged);
  const lines = file ? file.content.split("\n") : [];
  const shown = lines.slice(0, MAX_LINES_SHOWN);
  return (
    <section aria-label="Code viewer" className="flex min-h-0 flex-1 flex-col">
      <div className="flex items-center justify-between gap-2 border-b border-line px-3 py-2">
        <div className="min-w-0 truncate font-mono text-xs text-slate-300">{file ? file.path : "No file selected"}</div>
        <div className="flex shrink-0 items-center gap-2">
          {file && <span className="rounded bg-ok/15 px-2 py-0.5 text-[11px] text-ok">read-only</span>}
          {file && (
            <Button variant="ghost" onClick={onExplain} disabled={explaining} className="!px-2 !py-1 !text-xs">
              {explaining ? "Explaining…" : "Explain"}
            </Button>
          )}
        </div>
      </div>
      <div className="min-h-0 flex-1 overflow-auto py-2 font-mono text-xs leading-5">
        {loading && <div className="px-3"><Spinner label="Loading file…" /></div>}
        {error && <div className="px-3"><ErrorBanner message={error} /></div>}
        {!file && !loading && !error && <p className="px-3 font-sans text-sm text-mute">Choose a file in the explorer to read it here.</p>}
        {file && !loading && (
          <>
            {shown.map((text, i) => {
              const number = i + 1;
              const isFlagged = flaggedSet.has(number);
              return (
                <div
                  key={number}
                  data-flagged={isFlagged ? "true" : undefined}
                  className={"flex whitespace-pre px-3 " + (isFlagged ? "border-l-2 border-hi bg-hi/10" : "border-l-2 border-transparent")}
                >
                  <span className="w-9 shrink-0 select-none pr-3 text-right text-mute/70">{number}</span>
                  <span className="text-slate-200">{text}</span>
                </div>
              );
            })}
            {(file.truncated || lines.length > MAX_LINES_SHOWN) && (
              <p className="px-3 pt-2 font-sans text-xs text-mute">Only the first part of this large file is shown.</p>
            )}
          </>
        )}
      </div>
    </section>
  );
}
