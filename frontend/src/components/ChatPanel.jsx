import { useState } from "react";
import { Button, Spinner } from "./ui.jsx";

const SUGGESTIONS = [
  "What does this project do?",
  "Where does the program start?",
  "Are there any obvious bugs or security risks?",
];

export default function ChatPanel({ messages, busy, disabled, onSend }) {
  const [draft, setDraft] = useState("");

  const submit = (event) => {
    event.preventDefault();
    const text = draft.trim();
    if (!text || busy || disabled) return;
    setDraft("");
    onSend(text);
  };

  return (
    <section aria-label="AI chat" className="flex h-full min-h-0 flex-col">
      <div className="min-h-0 flex-1 space-y-3 overflow-auto p-4">
        {messages.length === 0 && (
          <div className="space-y-3">
            <p className="text-sm text-mute">
              {disabled ? "Connect to a project first, then ask questions about its code." : "Ask anything about this project. Answers use the real files and show which ones."}
            </p>
            {!disabled && (
              <div className="flex flex-wrap gap-2">
                {SUGGESTIONS.map((s) => (
                  <button
                    key={s}
                    type="button"
                    onClick={() => onSend(s)}
                    disabled={busy}
                    className="rounded-full border border-line px-3 py-1 text-xs text-slate-300 hover:bg-panel2 disabled:opacity-50"
                  >
                    {s}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
        {messages.map((m, i) => (
          <div key={i} className={m.role === "user" ? "flex justify-end" : "flex justify-start"}>
            <div
              className={
                "max-w-[85%] whitespace-pre-wrap rounded-xl px-3 py-2 text-sm " +
                (m.role === "user"
                  ? "rounded-br-sm bg-acc text-white"
                  : m.error
                    ? "rounded-bl-sm border border-hi/40 bg-hi/10 text-hi"
                    : "rounded-bl-sm border border-line bg-panel")
              }
            >
              {m.text}
              {m.sources && m.sources.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1">
                  {m.sources.map((s) => (
                    <span key={s} className="rounded border border-line bg-canvas px-2 py-0.5 font-mono text-[11px] text-mute">
                      {s}
                    </span>
                  ))}
                </div>
              )}
            </div>
          </div>
        ))}
        {busy && <Spinner label="Thinking…" />}
      </div>
      <form onSubmit={submit} className="flex gap-2 border-t border-line p-3">
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          disabled={disabled}
          maxLength={1000}
          placeholder={disabled ? "Connect to a project first" : "Ask about this repository…"}
          aria-label="Your question"
          className="min-w-0 flex-1 rounded-lg border border-line bg-canvas px-3 py-2 text-sm text-slate-200 placeholder:text-mute disabled:opacity-60"
        />
        <Button type="submit" disabled={disabled || busy || !draft.trim()} onClick={undefined}>
          Send
        </Button>
      </form>
    </section>
  );
}
