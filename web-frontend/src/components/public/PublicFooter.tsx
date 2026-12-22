import { Link } from "react-router-dom";

import BrandLogo from "@/components/brand/BrandLogo";

const COLUMNS = [
  {
    title: "Product",
    links: [
      ["Payments", "/payments"],
      ["Compliance", "/compliance"],
      ["Developers", "/developer"],
    ],
  },
  {
    title: "Account",
    links: [
      ["Sign in", "/login"],
      ["Create account", "/register"],
      ["Reset password", "/forgot-password"],
    ],
  },
];

/** The footer every public page shares. */
export default function PublicFooter() {
  return (
    <footer className="border-t border-border bg-secondary/30">
      <div className="container mx-auto grid gap-10 px-5 py-12 sm:px-6 md:grid-cols-[1.4fr_1fr_1fr]">
        <div className="space-y-3">
          <BrandLogo />
          <p className="max-w-xs text-sm leading-relaxed text-muted-foreground">
            Wallets, payments, a double-entry ledger and explained fraud
            decisions, behind one API.
          </p>
        </div>
        {COLUMNS.map((col) => (
          <div key={col.title}>
            <h3 className="mb-3 text-xs font-semibold uppercase tracking-[0.12em] text-muted-foreground">
              {col.title}
            </h3>
            <ul className="space-y-2 text-sm">
              {col.links.map(([label, to]) => (
                <li key={label}>
                  <Link
                    to={to}
                    className="text-foreground/80 transition-colors hover:text-foreground"
                  >
                    {label}
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <div className="border-t border-border/70">
        <p className="container mx-auto px-5 py-5 text-xs text-muted-foreground sm:px-6">
          © {new Date().getFullYear()} Flowlet, Inc. All rights reserved.
        </p>
      </div>
    </footer>
  );
}
