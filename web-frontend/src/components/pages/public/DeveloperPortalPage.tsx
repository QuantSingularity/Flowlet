import { Book, Code, KeyRound, Terminal, Zap } from "lucide-react";

import ProductPage, { PreviewWindow } from "@/components/public/ProductPage";

const FEATURES = [
  {
    icon: Book,
    title: "API Documentation",
    description: "Complete API reference with examples",
    tone: "bg-blue-500/10 text-blue-600 dark:text-blue-400",
  },
  {
    icon: Code,
    title: "SDKs & Libraries",
    description: "Official SDKs for all major languages",
    tone: "bg-violet-500/10 text-violet-600 dark:text-violet-400",
  },
  {
    icon: Zap,
    title: "Quick Start",
    description: "Get up and running in minutes",
    tone: "bg-amber-500/10 text-amber-600 dark:text-amber-400",
  },
  {
    icon: Terminal,
    title: "Sandbox Environment",
    description: "Test your integration safely",
    tone: "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400",
  },
];

const SNIPPET = [
  ["c", "# Create a sandbox deposit"],
  ["k", "curl"],
  ["t", " -X POST https://your-flowlet-host/api/v2/payments \\"],
  ["t", "  -H "],
  ["s", '"Authorization: Bearer fl_test_…"'],
  ["t", " \\"],
  ["t", "  -H "],
  ["s", '"Idempotency-Key: order-2291"'],
  ["t", " \\"],
  ["t", "  -d "],
  ["s", `'{"type": "deposit", "wallet_id": "wal_…",`],
  ["s", `       "amount": "250.00", "currency": "EUR"}'`],
] as const;

const COLORS = {
  c: "text-white/35",
  k: "text-sky-300",
  t: "text-white/80",
  s: "text-emerald-300",
} as const;

function lines() {
  // Group tokens into lines: a line ends after a token ending in "\" or a comment/last-string token.
  const out: { cls: string; text: string }[][] = [[]];
  SNIPPET.forEach(([kind, text]) => {
    out[out.length - 1].push({ cls: COLORS[kind], text });
    if (
      kind === "c" ||
      text.endsWith("\\") ||
      text.endsWith(",") ||
      text.endsWith("}'")
    )
      out.push([]);
  });
  return out.filter((l) => l.length);
}

export default function DeveloperPortalPage() {
  return (
    <ProductPage
      eyebrow="Developers"
      title="Developer"
      highlight="Portal"
      description="Everything you need to integrate Flowlet into your application"
      cta={{ label: "Get API Keys", to: "/register" }}
      features={FEATURES}
      closing={{
        title: "Test keys in seconds",
        body: "Sandbox keys start with fl_test_ and never move real money.",
        label: "Get API Keys",
        icon: KeyRound,
      }}
      preview={
        <PreviewWindow title="Terminal">
          <pre className="overflow-x-auto font-mono text-[12px] leading-6 sm:text-[13px]">
            {lines().map((l, i) => (
              <div key={i}>
                {l.map((t, j) => (
                  <span key={j} className={t.cls}>
                    {t.text}
                  </span>
                ))}
              </div>
            ))}
          </pre>
          <div className="mt-4 overflow-x-auto whitespace-nowrap rounded-lg border border-white/10 bg-white/[0.03] px-3 py-2 font-mono text-[12px] text-white/70">
            <span className="text-emerald-300">201</span> {"{"} "id": "pay_…",
            "status": "processing" {"}"}
          </div>
        </PreviewWindow>
      }
    />
  );
}
