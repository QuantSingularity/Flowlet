import { ArrowRight } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { Button } from "@/components/ui/button";

import PublicFooter from "./PublicFooter";
import PublicHeader from "./PublicHeader";

export type Feature = {
  icon: LucideIcon;
  title: string;
  description: string;
  tone: string;
};

/** Shared layout for the public product pages: hero beside a preview, feature grid, closing call to action. */
export default function ProductPage({
  eyebrow,
  title,
  highlight,
  description,
  cta,
  preview,
  features,
  closing,
}: {
  eyebrow: string;
  title: string;
  highlight?: string;
  description: string;
  cta: { label: string; to: string };
  preview: ReactNode;
  features: Feature[];
  closing?: { title: string; body: string; label: string; icon?: LucideIcon };
}) {
  const ClosingIcon = closing?.icon;
  return (
    <div className="min-h-screen bg-background text-foreground">
      <PublicHeader />
      <main>
        <section className="relative overflow-hidden">
          <div
            className="pointer-events-none absolute inset-0 bg-mesh opacity-80"
            aria-hidden="true"
          />
          <div className="container relative mx-auto grid grid-cols-1 items-center gap-12 px-5 py-16 sm:px-6 md:py-24 lg:grid-cols-[1.05fr_1fr]">
            <div className="text-center lg:text-left">
              <span className="mb-5 inline-flex items-center gap-2 rounded-full border border-border bg-background/70 px-3 py-1 text-xs font-medium text-muted-foreground">
                <span className="h-1.5 w-1.5 rounded-full bg-primary" />{" "}
                {eyebrow}
              </span>
              <h1 className="mb-5 text-4xl font-bold leading-[1.1] tracking-tight sm:text-5xl lg:text-[56px]">
                {title}
                {highlight && (
                  <>
                    {" "}
                    <span className="text-gradient">{highlight}</span>
                  </>
                )}
              </h1>
              <p className="mx-auto mb-8 max-w-xl text-lg leading-relaxed text-muted-foreground lg:mx-0">
                {description}
              </p>
              <div className="flex flex-col items-center gap-3 sm:flex-row sm:justify-center lg:justify-start">
                <Link to={cta.to} className="w-full sm:w-auto">
                  <Button
                    size="lg"
                    className="w-full gap-2 bg-gradient-brand px-7 shadow-md hover:opacity-90 sm:w-auto"
                  >
                    {cta.label} <ArrowRight className="h-4 w-4" />
                  </Button>
                </Link>
                <Link to="/login" className="w-full sm:w-auto">
                  <Button
                    size="lg"
                    variant="outline"
                    className="w-full px-7 sm:w-auto"
                  >
                    Try the demo
                  </Button>
                </Link>
              </div>
            </div>
            <div className="mx-auto w-full min-w-0 max-w-lg">{preview}</div>
          </div>
        </section>

        <section className="container mx-auto px-5 py-16 sm:px-6 md:py-20">
          <div className="grid gap-5 sm:grid-cols-2">
            {features.map(({ icon: Icon, title: t, description: d, tone }) => (
              <div
                key={t}
                className="group rounded-2xl border border-border bg-card p-6 transition-all duration-200 hover:-translate-y-0.5 hover:border-primary/40 hover:shadow-lg hover:shadow-primary/5"
              >
                <div
                  className={`mb-4 flex h-11 w-11 items-center justify-center rounded-xl ${tone}`}
                >
                  <Icon className="h-5 w-5" />
                </div>
                <h2 className="mb-1.5 font-semibold text-card-foreground">
                  {t}
                </h2>
                <p className="text-sm leading-relaxed text-muted-foreground">
                  {d}
                </p>
              </div>
            ))}
          </div>
        </section>

        {closing && (
          <section className="container mx-auto px-5 pb-20 sm:px-6">
            <div
              className="flex flex-col items-center gap-5 rounded-3xl p-10 text-center md:flex-row md:p-12 md:text-left"
              style={{ background: "hsl(var(--sidebar-background))" }}
            >
              {ClosingIcon && (
                <span className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-gradient-brand text-white">
                  <ClosingIcon className="h-6 w-6" />
                </span>
              )}
              <div className="flex-1">
                <h2 className="mb-1.5 text-2xl font-bold text-white">
                  {closing.title}
                </h2>
                <p className="text-white/60">{closing.body}</p>
              </div>
              <Link to="/register">
                <Button
                  size="lg"
                  className="gap-2 bg-white px-7 text-gray-900 hover:bg-white/90"
                >
                  {closing.label} <ArrowRight className="h-4 w-4" />
                </Button>
              </Link>
            </div>
          </section>
        )}
      </main>
      <PublicFooter />
    </div>
  );
}

/** A dark "window" used as the hero preview on product pages. */
export function PreviewWindow({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <div className="overflow-hidden rounded-2xl border border-white/10 bg-[#0b1220] text-left shadow-2xl shadow-primary/10">
      <div className="flex items-center gap-1.5 border-b border-white/10 px-4 py-3">
        <span className="h-2.5 w-2.5 rounded-full bg-red-400/70" />
        <span className="h-2.5 w-2.5 rounded-full bg-amber-400/70" />
        <span className="h-2.5 w-2.5 rounded-full bg-emerald-400/70" />
        <span className="ml-2 text-xs text-white/40">{title}</span>
      </div>
      <div className="p-4 sm:p-5">{children}</div>
    </div>
  );
}
