import {
  ArrowRight,
  CheckCircle,
  CreditCard,
  Globe,
  Shield,
  TrendingUp,
  Wallet,
  Zap,
} from "lucide-react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import PublicFooter from "@/components/public/PublicFooter";
import PublicHeader from "@/components/public/PublicHeader";

const features = [
  {
    icon: Wallet,
    title: "Digital Wallets",
    description:
      "Seamlessly manage multi-currency digital wallets with real-time balance tracking and instant transfers.",
    color: "bg-blue-500/10 text-blue-600 dark:text-blue-400",
  },
  {
    icon: CreditCard,
    title: "Card Issuance",
    description:
      "Issue virtual and physical cards instantly with comprehensive spend controls and limits.",
    color: "bg-violet-500/10 text-violet-600 dark:text-violet-400",
  },
  {
    icon: Shield,
    title: "Bank-Grade Security",
    description:
      "Enterprise-level encryption, fraud detection, and compliance built into every transaction.",
    color: "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400",
  },
  {
    icon: Zap,
    title: "Instant Payments",
    description:
      "Send and receive payments instantly with low fees and 150+ supported payment methods.",
    color: "bg-amber-500/10 text-amber-600 dark:text-amber-400",
  },
  {
    icon: Globe,
    title: "Global Reach",
    description:
      "Support for 50+ currencies with competitive FX rates and international transaction coverage.",
    color: "bg-pink-500/10 text-pink-600 dark:text-pink-400",
  },
  {
    icon: TrendingUp,
    title: "Analytics & Insights",
    description:
      "Track spending patterns, get actionable insights, and forecast your financial health.",
    color: "bg-cyan-500/10 text-cyan-600 dark:text-cyan-400",
  },
];

const benefits = [
  "KYC/AML Compliance Built-in",
  "Double-entry Ledger as Source of Truth",
  "Real-time Transaction Monitoring",
  "Advanced AI Fraud Detection",
  "Multi-factor Authentication",
  "Sandbox and Live Environments",
];

const figures = [
  { label: "Transactions/day", value: "2M+" },
  { label: "Countries supported", value: "150+" },
  { label: "API uptime", value: "99.99%" },
  { label: "Setup time", value: "< 1 day" },
];

const stats = [
  { label: "Journal entries balance per currency", value: "Every one" },
  { label: "Money-moving calls", value: "Idempotent" },
  { label: "Fraud decisions", value: "Explained" },
  { label: "Environments", value: "Sandbox + Live" },
];

export default function HomePage() {
  return (
    <div className="min-h-screen bg-background text-foreground">
      <PublicHeader />

      {/* ── Hero ── */}
      <section className="container mx-auto px-5 py-16 text-center sm:px-6 md:py-24">
        <Badge
          variant="secondary"
          className="mb-6 gap-1.5 px-3 py-1 text-xs font-medium"
        >
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
          Open source · Embedded finance platform
        </Badge>
        <h1 className="mb-6 text-4xl font-bold leading-tight tracking-tight text-foreground sm:text-5xl md:text-6xl">
          Embedded Finance
          <br />
          <span className="text-gradient">for Modern Builders</span>
        </h1>
        <p className="mx-auto mb-10 max-w-2xl text-lg leading-relaxed text-muted-foreground sm:text-xl">
          Integrate wallets, payments, and cards into your product in days - not
          months. Built for developers. Trusted by enterprises.
        </p>
        <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
          <Link to="/register">
            <Button
              size="lg"
              className="gap-2 px-8 bg-gradient-brand hover:opacity-90 transition-opacity shadow-md"
            >
              Start building free
              <ArrowRight className="h-4 w-4" />
            </Button>
          </Link>
          <Link to="/developer">
            <Button size="lg" variant="outline" className="gap-2 px-8">
              View docs
            </Button>
          </Link>
        </div>

        {/* Stats */}
        <div className="mx-auto mt-16 grid max-w-4xl grid-cols-2 gap-x-6 gap-y-8 border-t border-border/50 pt-8 md:grid-cols-4">
          {stats.map((item) => (
            <div key={item.label} className="text-center">
              <p className="text-xl font-bold text-foreground sm:text-2xl">
                {item.value}
              </p>
              <p className="mt-0.5 text-xs text-muted-foreground">
                {item.label}
              </p>
            </div>
          ))}
        </div>
        <div
          aria-label="Platform figures"
          className="mx-auto mt-8 grid max-w-4xl grid-cols-2 gap-x-6 gap-y-8 border-t border-border/50 pt-8 md:grid-cols-4"
        >
          {figures.map((item) => (
            <div key={item.label} className="text-center">
              <p className="text-gradient text-2xl font-bold tabular-nums sm:text-3xl">
                {item.value}
              </p>
              <p className="mt-0.5 text-xs text-muted-foreground">
                {item.label}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* ── Features ── */}
      <section className="container mx-auto px-5 py-16 sm:px-6 md:py-20">
        <div className="text-center mb-14">
          <h2 className="text-3xl font-bold mb-4 tracking-tight text-foreground">
            Everything you need
          </h2>
          <p className="text-muted-foreground max-w-xl mx-auto">
            A complete suite of financial services that integrates seamlessly
            into your stack.
          </p>
        </div>
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-5">
          {features.map((feature) => {
            const Icon = feature.icon;
            return (
              <div
                key={feature.title}
                className="group p-6 rounded-2xl border border-border bg-card hover:border-primary/40 hover:shadow-lg hover:shadow-primary/5 transition-all duration-200 card-hover"
              >
                <div
                  className={`w-11 h-11 rounded-xl ${feature.color} flex items-center justify-center mb-4 group-hover:scale-110 transition-transform duration-200`}
                >
                  <Icon className="h-5 w-5" />
                </div>
                <h3 className="font-semibold mb-2 text-card-foreground">
                  {feature.title}
                </h3>
                <p className="text-sm text-muted-foreground leading-relaxed">
                  {feature.description}
                </p>
              </div>
            );
          })}
        </div>
      </section>

      {/* ── Compliance / Security strip ── */}
      <section className="container mx-auto px-5 py-16 sm:px-6 md:py-20">
        <div
          className="rounded-3xl p-10 md:p-16"
          style={{ background: "hsl(var(--sidebar-background))" }}
        >
          <div className="max-w-3xl mx-auto">
            <h2
              className="text-3xl font-bold mb-3 tracking-tight"
              style={{ color: "hsl(var(--sidebar-foreground))" }}
            >
              Compliance & security, built in
            </h2>
            <p
              className="mb-10"
              style={{ color: "hsl(var(--sidebar-foreground) / 0.6)" }}
            >
              We handle the regulatory complexity so you can focus on your
              product.
            </p>
            <div className="grid sm:grid-cols-2 gap-4">
              {benefits.map((benefit) => (
                <div key={benefit} className="flex items-center gap-3">
                  <CheckCircle
                    className="h-4 w-4 shrink-0"
                    style={{ color: "hsl(var(--sidebar-primary))" }}
                  />
                  <span
                    className="text-sm"
                    style={{ color: "hsl(var(--sidebar-foreground) / 0.8)" }}
                  >
                    {benefit}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* ── CTA ── */}
      <section className="container mx-auto px-5 py-16 sm:px-6 md:py-20 text-center">
        <div className="rounded-3xl border-2 border-primary/20 bg-primary/5 p-12 md:p-16">
          <h2 className="text-3xl font-bold mb-4 tracking-tight text-foreground">
            Ready to build?
          </h2>
          <p className="text-muted-foreground mb-8 max-w-lg mx-auto">
            Join hundreds of companies using Flowlet to embed financial services
            into their products.
          </p>
          <Link to="/register">
            <Button
              size="lg"
              className="gap-2 px-10 bg-gradient-brand hover:opacity-90 transition-opacity shadow-md"
            >
              Get started free
              <ArrowRight className="h-4 w-4" />
            </Button>
          </Link>
        </div>
      </section>

      <PublicFooter />
    </div>
  );
}
