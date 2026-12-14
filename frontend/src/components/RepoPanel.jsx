import { useState } from "react";
import { languageBar } from "../lib/format.js";
import { Spinner } from "./ui.jsx";

function Stat({ value, label }) {
  return (
    <div className="rounded-lg border border-line bg-canvas px-3 py-2">
      <div className="truncate text-lg font-semibold">{value}</div>
      <div className="text-xs text-mute">{label}</div>
    </div>
  );
}

export default function RepoPanel({
  projects,
  rootConfigured,
  githubConfigured = false,
  selectedPath,
  summary,
  connecting,
  onSelect,
  onConnectGitHub,
}) {
  const [mode, setMode] = useState("local");
  const [github, setGithub] = useState("");
  const bars = summary ? languageBar(summary.languages) : [];
  return (
    <section aria-label="Repository connection" className="space-y-4 p-4">
      <h2 className="text-xs font-semibold uppercase tracking-wider text-mute">Repository</h2>

      <div className="grid grid-cols-2 gap-1 rounded-lg border border-line bg-canvas p-1 text-sm" role="tablist">
        {[
          ["local", "Local"],
          ["github", "GitHub"],
        ].map(([id, label]) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={mode === id}
            onClick={() => setMode(id)}
            className={"rounded-md py-1 text-center " + (mode === id ? "bg-panel2 text-slate-100" : "text-mute hover:text-slate-200")}
          >
            {label}
          </button>
        ))}
      </div>

      {mode === "github" ? (
        !githubConfigured ? (
          <p className="rounded-lg border border-med/40 bg-med/10 p-3 text-sm text-med">
            Set <code className="font-mono">GITHUB_PERSONAL_ACCESS_TOKEN</code> in <code className="font-mono">backend/.env</code>,
            then restart the backend.
          </p>
        ) : (
          <form
            className="space-y-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (github.trim() && !connecting) onConnectGitHub(github.trim());
            }}
          >
            <label className="block text-sm">
              <span className="mb-1 block text-mute">Repository (owner/repo or URL)</span>
              <input
                value={github}
                onChange={(e) => setGithub(e.target.value)}
                maxLength={200}
                placeholder="octocat/Hello-World"
                className="w-full rounded-lg border border-line bg-canvas px-3 py-2 text-slate-200 placeholder:text-mute"
              />
            </label>
            <button
              type="submit"
              disabled={connecting || !github.trim()}
              className="w-full rounded-lg bg-acc px-3 py-2 text-sm font-semibold text-white disabled:opacity-50"
            >
              Connect
            </button>
            <p className="text-xs text-mute">Read-only. Large repositories are reviewed from their main source files.</p>
          </form>
        )
      ) : !rootConfigured ? (
        <p className="rounded-lg border border-med/40 bg-med/10 p-3 text-sm text-med">
          Set <code className="font-mono">ALLOWED_REPO_ROOT</code> in <code className="font-mono">backend/.env</code> to
          the folder that contains your projects, then restart the backend.
        </p>
      ) : projects.length === 0 ? (
        <p className="rounded-lg border border-line p-3 text-sm text-mute">
          No project folders were found inside <code className="font-mono">ALLOWED_REPO_ROOT</code>.
        </p>
      ) : (
        <label className="block text-sm">
          <span className="mb-1 block text-mute">Project folder</span>
          <select
            value={selectedPath && !selectedPath.startsWith("github:") ? selectedPath : ""}
            onChange={(e) => e.target.value && onSelect(e.target.value)}
            disabled={connecting}
            className="w-full rounded-lg border border-line bg-canvas px-3 py-2 text-slate-200 disabled:opacity-60"
          >
            <option value="">Choose a project…</option>
            {projects.map((p) => (
              <option key={p.path} value={p.path}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
      )}

      {connecting && <Spinner label="Connecting…" />}

      {summary && !connecting && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-2">
            <Stat value={summary.total_files} label="files" />
            <Stat value={summary.total_code_lines == null ? "n/a" : summary.total_code_lines.toLocaleString("en-US")} label="code lines" />
            <Stat value={summary.git_branch || "n/a"} label="git branch" />
            <Stat value={Object.keys(summary.languages).length} label="languages" />
          </div>
          {bars.length > 0 && (
            <div>
              <div className="mb-1 text-xs font-semibold uppercase tracking-wider text-mute">Languages</div>
              <div className="flex h-2 overflow-hidden rounded-full bg-canvas">
                {bars.map((b) => (
                  <span key={b.name} className={b.color} style={{ width: `${b.percent}%` }} title={`${b.name} ${b.percent}%`} />
                ))}
              </div>
              <ul className="mt-2 space-y-0.5 text-xs text-mute">
                {bars.map((b) => (
                  <li key={b.name} className="flex justify-between">
                    <span>{b.name}</span>
                    <span>{b.percent}%</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {summary.key_files.length > 0 && (
            <div>
              <div className="mb-1 text-xs font-semibold uppercase tracking-wider text-mute">Key files</div>
              <ul className="space-y-0.5 font-mono text-xs text-slate-300">
                {summary.key_files.map((f) => (
                  <li key={f} className="truncate">{f}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
