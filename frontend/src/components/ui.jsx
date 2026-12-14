// Small shared pieces.

export function Spinner({ label }) {
  return (
    <span className="inline-flex items-center gap-2 text-mute text-sm" role="status">
      <span className="h-4 w-4 rounded-full border-2 border-line border-t-acc animate-spin" aria-hidden="true" />
      {label}
    </span>
  );
}

export function ErrorBanner({ message, onDismiss }) {
  if (!message) return null;
  return (
    <div role="alert" className="flex items-start justify-between gap-3 rounded-lg border border-hi/40 bg-hi/10 px-3 py-2 text-sm text-hi">
      <span>{message}</span>
      {onDismiss && (
        <button type="button" onClick={onDismiss} className="shrink-0 text-hi/80 hover:text-hi" aria-label="Dismiss error">
          ✕
        </button>
      )}
    </div>
  );
}

export function Tabs({ tabs, active, onChange }) {
  return (
    <div role="tablist" className="flex gap-1 border-b border-line px-4 pt-2">
      {tabs.map((tab) => (
        <button
          key={tab.id}
          type="button"
          role="tab"
          aria-selected={active === tab.id}
          onClick={() => onChange(tab.id)}
          className={
            "px-4 py-2 text-sm border-b-2 -mb-px " +
            (active === tab.id ? "border-acc text-slate-100" : "border-transparent text-mute hover:text-slate-200")
          }
        >
          {tab.label}
        </button>
      ))}
    </div>
  );
}

export function Button({ children, variant = "primary", ...props }) {
  const styles = {
    primary: "bg-acc text-white hover:bg-acc/90",
    ghost: "border border-line text-slate-200 hover:bg-panel2",
    danger: "border border-hi/50 text-hi hover:bg-hi/10",
  };
  return (
    <button
      type="button"
      {...props}
      className={`rounded-lg px-4 py-2 text-sm font-semibold disabled:opacity-50 disabled:cursor-not-allowed ${styles[variant]} ${props.className || ""}`}
    >
      {children}
    </button>
  );
}
