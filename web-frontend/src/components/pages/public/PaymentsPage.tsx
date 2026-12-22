import { CreditCard, DollarSign, Globe, Shield, Zap } from "lucide-react";

import ProductPage, { PreviewWindow } from "@/components/public/ProductPage";

const FEATURES = [
  {
    icon: Zap,
    title: "Instant Transfers",
    description: "Real-time payment processing with sub-second settlements",
    tone: "bg-amber-500/10 text-amber-600 dark:text-amber-400",
  },
  {
    icon: Globe,
    title: "Global Coverage",
    description: "Accept payments from 190+ countries in 135+ currencies",
    tone: "bg-blue-500/10 text-blue-600 dark:text-blue-400",
  },
  {
    icon: Shield,
    title: "Fraud Prevention",
    description: "AI-powered fraud detection with 99.9% accuracy",
    tone: "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400",
  },
  {
    icon: DollarSign,
    title: "Low Fees",
    description: "Competitive rates starting at 0.5% per transaction",
    tone: "bg-violet-500/10 text-violet-600 dark:text-violet-400",
  },
];

const ROWS = [
  {
    kind: "Deposit",
    who: "Card top-up",
    amount: "+€250.00",
    status: "succeeded",
    tone: "text-emerald-300 bg-emerald-400/10",
  },
  {
    kind: "Transfer",
    who: "Rent split",
    amount: "−€640.00",
    status: "succeeded",
    tone: "text-emerald-300 bg-emerald-400/10",
  },
  {
    kind: "Withdrawal",
    who: "To bank",
    amount: "−€4,500.00",
    status: "in review",
    tone: "text-amber-300 bg-amber-400/10",
  },
  {
    kind: "Refund",
    who: "Order #2291",
    amount: "+€38.90",
    status: "processing",
    tone: "text-sky-300 bg-sky-400/10",
  },
];

export default function PaymentsPage() {
  return (
    <ProductPage
      eyebrow="Payments"
      title="Payment Processing"
      highlight="Made Simple"
      description="Accept payments globally with our secure, fast, and reliable payment infrastructure"
      cta={{ label: "Start Processing", to: "/register" }}
      features={FEATURES}
      closing={{
        title: "Ready to accept payments?",
        body: "Get started in minutes with our easy integration",
        label: "Create Account",
        icon: CreditCard,
      }}
      preview={
        <PreviewWindow title="Payments · sandbox example">
          <ul className="divide-y divide-white/10">
            {ROWS.map((r) => (
              <li
                key={r.who}
                className="flex items-center gap-3 py-3 first:pt-0 last:pb-0"
              >
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium text-white">{r.kind}</p>
                  <p className="truncate text-xs text-white/45">{r.who}</p>
                </div>
                <span
                  className={`rounded-md px-2 py-0.5 text-[11px] font-medium ${r.tone}`}
                >
                  {r.status}
                </span>
                <span className="w-24 text-right font-mono text-sm tabular-nums text-white">
                  {r.amount}
                </span>
              </li>
            ))}
          </ul>
        </PreviewWindow>
      }
    />
  );
}
