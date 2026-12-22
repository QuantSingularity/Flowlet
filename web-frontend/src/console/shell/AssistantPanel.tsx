import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Send, Sparkles, X } from "lucide-react";

import { post } from "../api";
import { Btn, Input } from "../ui";

type Source = { tool: string; args: Record<string, unknown>; link?: string };
type Msg = { role: "user" | "assistant"; text: string; sources?: Source[] };

const SUGGESTIONS = [
  "What's in the review queue?",
  "Why did payments fail today?",
  "Does the ledger balance?",
  "Which workflows need approval?",
];

function Rich({ text }: { text: string }) {
  // minimal formatting: **bold** and line breaks, no HTML injection
  return (
    <>
      {text.split("\n").map((line, i) => (
        <p key={i} className="mb-1 last:mb-0">
          {line
            .split(/(\*\*[^*]+\*\*)/g)
            .map((part, j) =>
              part.startsWith("**") ? (
                <strong key={j}>{part.slice(2, -2)}</strong>
              ) : (
                <span key={j}>{part}</span>
              ),
            )}
        </p>
      ))}
    </>
  );
}

export default function AssistantPanel({ onClose }: { onClose: () => void }) {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => end.current?.scrollIntoView({ behavior: "smooth" }), [msgs]);

  const ask = async (question: string) => {
    if (!question.trim() || busy) return;
    setQ("");
    setMsgs((m) => [...m, { role: "user", text: question }]);
    setBusy(true);
    try {
      const r = await post<{ answer: string; sources: Source[] }>(
        "/assistant/ask",
        { question },
      );
      setMsgs((m) => [
        ...m,
        { role: "assistant", text: r.answer, sources: r.sources },
      ]);
    } catch (e) {
      setMsgs((m) => [
        ...m,
        {
          role: "assistant",
          text: `I couldn't look that up: ${(e as Error).message}`,
        },
      ]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <aside
      className="fixed inset-y-0 right-0 z-50 flex h-full w-full max-w-[380px] shrink-0 flex-col border-l border-c-border bg-c-raised shadow-2xl xl:static xl:w-[340px] xl:shadow-none"
      aria-label="Assistant"
    >
      <header className="flex items-center justify-between border-b border-c-border px-4 py-3">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-c-sky" />
          <span className="text-[13px] font-semibold">Assistant</span>
        </div>
        <button
          onClick={onClose}
          aria-label="Close assistant"
          className="text-c-faint hover:text-c-text"
        >
          <X className="h-4 w-4" />
        </button>
      </header>
      <div className="border-b border-c-border bg-c-bg/60 px-4 py-2 text-[11px] text-c-faint">
        No language model is connected. Answers come from direct lookups of data
        your role can see, with the lookup shown.
      </div>
      <div className="console-scroll flex-1 space-y-3 overflow-y-auto px-4 py-3">
        {msgs.length === 0 && (
          <div className="space-y-2">
            <p className="text-[12px] text-c-muted">
              Ask about a payment id, or try:
            </p>
            {SUGGESTIONS.map((s) => (
              <button
                key={s}
                onClick={() => ask(s)}
                className="block w-full rounded-md border border-c-border bg-c-surface px-3 py-2 text-left text-[12px] text-c-text hover:bg-c-hover"
              >
                {s}
              </button>
            ))}
          </div>
        )}
        {msgs.map((m, i) => (
          <div key={i} className={m.role === "user" ? "flex justify-end" : ""}>
            <div
              className={
                m.role === "user"
                  ? "max-w-[85%] rounded-lg bg-c-sky-soft px-3 py-2 text-[13px] text-c-text"
                  : "text-[13px] text-c-text"
              }
            >
              <Rich text={m.text} />
              {m.sources && m.sources.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {m.sources.map((s, j) =>
                    s.link ? (
                      <Link
                        key={j}
                        to={s.link}
                        className="num rounded border border-c-border px-1.5 py-0.5 text-[10.5px] text-c-sky hover:bg-c-hover"
                      >
                        {s.tool}
                      </Link>
                    ) : (
                      <span
                        key={j}
                        className="num rounded border border-c-border px-1.5 py-0.5 text-[10.5px] text-c-faint"
                      >
                        {s.tool}
                      </span>
                    ),
                  )}
                </div>
              )}
            </div>
          </div>
        ))}
        {busy && <div className="skeleton h-4 w-32" />}
        <div ref={end} />
      </div>
      <form
        className="flex gap-2 border-t border-c-border p-3"
        onSubmit={(e) => {
          e.preventDefault();
          ask(q);
        }}
      >
        <Input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Ask about your data…"
          aria-label="Question"
        />
        <Btn
          type="submit"
          variant="primary"
          size="md"
          busy={busy}
          icon={<Send className="h-3.5 w-3.5" />}
          aria-label="Send"
        />
      </form>
    </aside>
  );
}
