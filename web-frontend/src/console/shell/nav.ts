import {
  Activity,
  BookOpen,
  Building2,
  Code2,
  FileSearch,
  GitBranch,
  LayoutDashboard,
  ListChecks,
  Scale,
  ShieldAlert,
  Wallet,
  ArrowLeftRight,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

export type NavItem = {
  to: string;
  label: string;
  icon: LucideIcon;
  perm?: string;
  keywords?: string;
};
export type NavGroup = { label: string | null; items: NavItem[] };

export const NAV: NavGroup[] = [
  {
    label: null,
    items: [
      {
        to: "/app",
        label: "Overview",
        icon: LayoutDashboard,
        perm: "payments:read",
      },
    ],
  },
  {
    label: "Finance",
    items: [
      {
        to: "/app/payments",
        label: "Payments",
        icon: ArrowLeftRight,
        perm: "payments:read",
        keywords: "transfer refund",
      },
      {
        to: "/app/accounts",
        label: "Accounts",
        icon: Wallet,
        perm: "wallets:read",
        keywords: "wallets balances",
      },
      {
        to: "/app/ledger",
        label: "Ledger",
        icon: BookOpen,
        perm: "ledger:read",
        keywords: "journal trial balance",
      },
      {
        to: "/app/reconciliation",
        label: "Reconciliation",
        icon: Scale,
        perm: "recon:run",
        keywords: "discrepancies",
      },
    ],
  },
  {
    label: "Intelligence",
    items: [
      {
        to: "/app/fraud",
        label: "Fraud",
        icon: ShieldAlert,
        perm: "fraud:read",
        keywords: "alerts risk review",
      },
      {
        to: "/app/compliance",
        label: "Compliance",
        icon: FileSearch,
        perm: "compliance:read",
        keywords: "screening cases",
      },
    ],
  },
  {
    label: "Automation",
    items: [
      {
        to: "/app/workflows",
        label: "Workflows",
        icon: GitBranch,
        perm: "workflows:read",
        keywords: "approvals",
      },
    ],
  },
  {
    label: "Platform",
    items: [
      {
        to: "/app/developers",
        label: "Developers",
        icon: Code2,
        perm: "developers:manage",
        keywords: "api keys webhooks",
      },
      {
        to: "/app/organization",
        label: "Organization",
        icon: Building2,
        keywords: "members roles audit",
      },
      {
        to: "/app/system",
        label: "System",
        icon: Activity,
        perm: "audit:read",
        keywords: "health status",
      },
    ],
  },
];

export const QUICK_ACTIONS = [
  {
    label: "New payment",
    to: "/app/payments?new=1",
    icon: ArrowLeftRight,
    perm: "payments:create",
  },
  {
    label: "New wallet",
    to: "/app/accounts?new=1",
    icon: Wallet,
    perm: "wallets:manage",
  },
  {
    label: "Run reconciliation",
    to: "/app/reconciliation?run=1",
    icon: Scale,
    perm: "recon:run",
  },
  {
    label: "Open review queue",
    to: "/app/fraud",
    icon: ListChecks,
    perm: "fraud:read",
  },
];

/** Phone bottom bar: the first four of these the role may use, then "More". */
const BOTTOM = [
  "/app",
  "/app/payments",
  "/app/fraud",
  "/app/accounts",
  "/app/ledger",
];
export const BOTTOM_NAV: NavItem[] = BOTTOM.map((to) =>
  NAV.flatMap((g) => g.items).find((i) => i.to === to),
).filter((i): i is NavItem => Boolean(i));
