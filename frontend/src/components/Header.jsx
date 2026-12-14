function Pill({ tone, children }) {
  const dot = { ok: "bg-ok", warn: "bg-med", bad: "bg-hi", idle: "bg-mute" }[tone];
  return (
    <span className="inline-flex items-center gap-2 rounded-full border border-line px-3 py-1 text-xs text-mute">
      <span className={`h-2 w-2 rounded-full ${dot}`} aria-hidden="true" />
      {children}
    </span>
  );
}

export default function Header({ health, backendError }) {
  return (
    <header className="flex h-14 shrink-0 items-center justify-between border-b border-line bg-panel px-5">
      <div className="flex items-center gap-3 font-semibold">
        <span className="grid h-7 w-7 place-items-center rounded-lg bg-gradient-to-br from-acc to-violet-500 text-xs">AI</span>
        AI Developer Assistant
      </div>
      <div className="flex flex-wrap items-center justify-end gap-2">
        {backendError ? (
          <Pill tone="bad">Backend offline</Pill>
        ) : !health ? (
          <Pill tone="idle">Connecting…</Pill>
        ) : (
          <>
            <Pill tone={health.groq_configured ? "ok" : "warn"}>
              {health.groq_configured ? `Groq · ${health.groq_model}` : "Groq key missing"}
            </Pill>
            <Pill tone={health.github_configured ? "ok" : "idle"}>
              {health.github_configured ? "GitHub token set" : "GitHub not set"}
            </Pill>
          </>
        )}
        <span className="rounded-full border border-line px-3 py-1 font-mono text-xs text-mute">read-only</span>
      </div>
    </header>
  );
}
