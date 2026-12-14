import { useState } from "react";
import Markdown from "../lib/markdown.jsx";
import { Button, Spinner } from "./ui.jsx";

export default function DocsPanel({ markdown, busy, disabled, onGenerate, onDownload }) {
  const [view, setView] = useState("preview");
  const [copied, setCopied] = useState(false);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(markdown);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard may be blocked; Download still works */
    }
  };

  return (
    <section aria-label="Documentation" className="space-y-4 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold">Documentation</h2>
          <p className="text-xs text-mute">Generates a README draft. Nothing is written to your project folder.</p>
        </div>
        <Button onClick={onGenerate} disabled={disabled || busy}>
          {markdown ? "Regenerate" : "Generate README"}
        </Button>
      </div>

      {busy && <Spinner label="Writing documentation…" />}
      {!markdown && !busy && (
        <p className="text-sm text-mute">{disabled ? "Connect to a project first." : "Generate a README from the real project files."}</p>
      )}

      {markdown && !busy && (
        <>
          <div className="flex flex-wrap items-center gap-2">
            {["preview", "source"].map((v) => (
              <button
                key={v}
                type="button"
                aria-pressed={view === v}
                onClick={() => setView(v)}
                className={"rounded-md px-3 py-1 text-xs " + (view === v ? "bg-panel2 text-slate-100" : "text-mute hover:text-slate-200")}
              >
                {v === "preview" ? "Preview" : "Markdown"}
              </button>
            ))}
            <span className="flex-1" />
            <Button variant="ghost" onClick={copy} className="!px-3 !py-1 !text-xs">{copied ? "Copied" : "Copy"}</Button>
            <Button variant="ghost" onClick={onDownload} className="!px-3 !py-1 !text-xs">Download .md</Button>
          </div>
          {view === "preview" ? (
            <div className="rounded-lg border border-line bg-panel p-4"><Markdown text={markdown} /></div>
          ) : (
            <pre className="max-h-[60vh] overflow-auto whitespace-pre-wrap rounded-lg border border-line bg-canvas p-4 font-mono text-xs">{markdown}</pre>
          )}
        </>
      )}
    </section>
  );
}
