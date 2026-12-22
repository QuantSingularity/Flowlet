import {
  AlertTriangle,
  CheckCircle,
  FileText,
  Shield,
  ShieldCheck,
} from "lucide-react";

import ProductPage, { PreviewWindow } from "@/components/public/ProductPage";

const FEATURES = [
  {
    icon: Shield,
    title: "KYC/AML",
    description:
      "Automated identity verification and anti-money laundering checks",
    tone: "bg-blue-500/10 text-blue-600 dark:text-blue-400",
  },
  {
    icon: FileText,
    title: "Audit Trails",
    description: "Complete transaction history with detailed audit logs",
    tone: "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400",
  },
  {
    icon: CheckCircle,
    title: "Regulatory Compliance",
    description: "Built-in compliance with GDPR, PSD2, and FinCEN",
    tone: "bg-violet-500/10 text-violet-600 dark:text-violet-400",
  },
  {
    icon: AlertTriangle,
    title: "Risk Management",
    description: "Real-time risk scoring and fraud prevention",
    tone: "bg-amber-500/10 text-amber-600 dark:text-amber-400",
  },
];

const CHECKS = [
  {
    name: "Maria Okafor",
    result: "clear",
    tone: "text-emerald-300 bg-emerald-400/10",
  },
  {
    name: "Acme Shell Ltd",
    result: "potential match",
    tone: "text-amber-300 bg-amber-400/10",
  },
  {
    name: "Jonas Lindqvist",
    result: "clear",
    tone: "text-emerald-300 bg-emerald-400/10",
  },
];

export default function CompliancePage() {
  return (
    <ProductPage
      eyebrow="Compliance"
      title="Compliance"
      highlight="Built-In"
      description="Stay compliant with financial regulations across all jurisdictions"
      cta={{ label: "Get started", to: "/register" }}
      features={FEATURES}
      closing={{
        title: "Every decision on the record",
        body: "Screenings, case notes and approvals land in an append-only audit log.",
        label: "Create Account",
        icon: ShieldCheck,
      }}
      preview={
        <PreviewWindow title="Screening · sandbox example">
          <ul className="space-y-2.5">
            {CHECKS.map((c) => (
              <li
                key={c.name}
                className="flex items-center justify-between rounded-xl border border-white/10 bg-white/[0.03] px-3.5 py-3"
              >
                <span className="text-sm text-white">{c.name}</span>
                <span
                  className={`rounded-md px-2 py-0.5 text-[11px] font-medium ${c.tone}`}
                >
                  {c.result}
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-4 rounded-lg bg-amber-400/10 px-3 py-2 text-xs text-amber-200/90">
            Potential matches open a case for an analyst to confirm or clear.
          </p>
        </PreviewWindow>
      }
    />
  );
}
