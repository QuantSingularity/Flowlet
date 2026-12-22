import { ArrowRight, Menu, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";

import BrandLogo from "@/components/brand/BrandLogo";
import { Button } from "@/components/ui/button";
import { useAppSelector } from "@/hooks/redux";
import { cn } from "@/lib/utils";

const LINKS = [
  { to: "/payments", label: "Payments" },
  { to: "/compliance", label: "Compliance" },
  { to: "/developer", label: "Developers" },
];

/** The header every public page shares, with a mobile menu below md. */
export default function PublicHeader() {
  const [open, setOpen] = useState(false);
  const signedIn = useAppSelector((s) => s.auth.isAuthenticated);
  const { pathname } = useLocation();

  useEffect(() => setOpen(false), [pathname]);

  const link = ({ isActive }: { isActive: boolean }) =>
    cn(
      "rounded-md px-3 py-1.5 text-sm transition-colors",
      isActive
        ? "bg-secondary font-medium text-foreground"
        : "text-muted-foreground hover:text-foreground",
    );

  return (
    <header className="sticky top-0 z-50 border-b border-border/60 bg-background/80 backdrop-blur-xl">
      <div className="container mx-auto flex h-16 items-center justify-between gap-4 px-5 sm:px-6">
        <BrandLogo />
        <nav aria-label="Main" className="hidden items-center gap-1 md:flex">
          {LINKS.map((l) => (
            <NavLink key={l.to} to={l.to} className={link}>
              {l.label}
            </NavLink>
          ))}
        </nav>
        <div className="flex items-center gap-2">
          <div className="hidden items-center gap-2 sm:flex">
            {signedIn ? (
              <Link to="/app">
                <Button
                  size="sm"
                  className="gap-1.5 bg-gradient-brand hover:opacity-90"
                >
                  Open console <ArrowRight className="h-3.5 w-3.5" />
                </Button>
              </Link>
            ) : (
              <>
                <Link to="/login">
                  <Button variant="ghost" size="sm">
                    Sign in
                  </Button>
                </Link>
                <Link to="/register">
                  <Button
                    size="sm"
                    className="gap-1.5 bg-gradient-brand hover:opacity-90"
                  >
                    Get started <ArrowRight className="h-3.5 w-3.5" />
                  </Button>
                </Link>
              </>
            )}
          </div>
          <button
            type="button"
            onClick={() => setOpen((o) => !o)}
            aria-label={open ? "Close menu" : "Open menu"}
            aria-expanded={open}
            className="flex h-10 w-10 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground md:hidden"
          >
            {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
      </div>
      {open && (
        <nav
          aria-label="Mobile"
          className="border-t border-border/60 bg-background px-5 pb-5 pt-3 md:hidden"
        >
          <div className="space-y-1">
            {LINKS.map((l) => (
              <NavLink
                key={l.to}
                to={l.to}
                className={({ isActive }) =>
                  cn(
                    "block rounded-lg px-3 py-2.5 text-[15px]",
                    isActive
                      ? "bg-secondary font-medium"
                      : "text-muted-foreground hover:bg-secondary",
                  )
                }
              >
                {l.label}
              </NavLink>
            ))}
          </div>
          <div className="mt-4 grid grid-cols-2 gap-2">
            {signedIn ? (
              <Link to="/app" className="col-span-2">
                <Button className="w-full bg-gradient-brand">
                  Open console
                </Button>
              </Link>
            ) : (
              <>
                <Link to="/login">
                  <Button variant="outline" className="w-full">
                    Sign in
                  </Button>
                </Link>
                <Link to="/register">
                  <Button className="w-full bg-gradient-brand">
                    Get started
                  </Button>
                </Link>
              </>
            )}
          </div>
        </nav>
      )}
    </header>
  );
}
