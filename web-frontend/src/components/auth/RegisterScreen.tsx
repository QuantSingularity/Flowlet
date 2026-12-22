import { zodResolver } from "@hookform/resolvers/zod";
import {
  ArrowDownLeft,
  BookOpen,
  CheckCircle2,
  Eye,
  EyeOff,
  Loader2,
  ShieldCheck,
  Webhook,
} from "lucide-react";
import React, { useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { z } from "zod";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAppDispatch } from "@/hooks/redux";
import { registerUser } from "@/store/authSlice";
import BrandLogo from "@/components/brand/BrandLogo";

const schema = z
  .object({
    firstName: z.string().min(1, "First name is required"),
    lastName: z.string().min(1, "Last name is required"),
    email: z.string().email("Enter a valid email"),
    password: z.string().min(8, "Password must be at least 8 characters"),
    confirmPassword: z.string(),
  })
  .refine((d) => d.password === d.confirmPassword, {
    message: "Passwords don't match",
    path: ["confirmPassword"],
  });

type FormData = z.infer<typeof schema>;

const STEPS = [
  {
    title: "Create your workspace",
    body: "An organization with its own sandbox and live environment.",
  },
  {
    title: "Explore the sandbox",
    body: "Move test money through wallets, the ledger and fraud screening.",
  },
  {
    title: "Go live",
    body: "Switch environments once your payment provider is connected.",
  },
];

const TRACE = [
  { icon: ShieldCheck, label: "Screened", detail: "risk 12 · allowed" },
  { icon: BookOpen, label: "Journal entry posted", detail: "debits = credits" },
  { icon: Webhook, label: "Webhook delivered", detail: "200 OK · 84 ms" },
];

/** Left half on large screens: what happens after signing up. */
function SignupHero() {
  return (
    <div
      className="relative hidden flex-col justify-between overflow-hidden p-12 lg:flex lg:w-[48%]"
      style={{ background: "hsl(var(--sidebar-background))" }}
    >
      <div
        className="absolute -right-32 -top-32 h-96 w-96 rounded-full opacity-20"
        style={{
          background:
            "radial-gradient(circle, hsl(var(--primary)) 0%, transparent 70%)",
        }}
      />
      <div
        className="absolute -bottom-24 -left-24 h-80 w-80 rounded-full opacity-15"
        style={{
          background:
            "radial-gradient(circle, hsl(190 90% 60%) 0%, transparent 70%)",
        }}
      />

      <div className="relative z-10">
        <BrandLogo size="lg" tone="light" />
      </div>

      <div className="relative z-10 space-y-9">
        <div className="space-y-4">
          <div className="inline-flex items-center gap-2 rounded-full bg-white/10 px-3.5 py-1.5 text-xs font-medium text-white/80">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" /> Free
            sandbox · no card needed
          </div>
          <h1 className="max-w-md text-[42px] font-bold leading-[1.1] tracking-tight text-white">
            From sign-up to your{" "}
            <span className="text-gradient">first payment</span> in minutes
          </h1>
        </div>

        <ol aria-label="How it works" className="space-y-4">
          {STEPS.map((step, i) => (
            <li key={step.title} className="flex gap-4">
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-white/20 bg-white/10 text-sm font-semibold text-white">
                {i + 1}
              </span>
              <div>
                <p className="text-sm font-medium text-white">{step.title}</p>
                <p className="text-xs leading-relaxed text-white/55">
                  {step.body}
                </p>
              </div>
            </li>
          ))}
        </ol>

        <figure className="max-w-sm rounded-2xl border border-white/10 bg-white/[0.06] p-4 backdrop-blur-sm">
          <figcaption className="mb-3 flex items-center justify-between text-[11px] uppercase tracking-[0.12em] text-white/40">
            Example sandbox payment{" "}
            <span className="rounded bg-amber-400/15 px-1.5 py-0.5 text-[10px] text-amber-300">
              test data
            </span>
          </figcaption>
          <div className="mb-3 flex items-center gap-3">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-400/15 text-emerald-300">
              <ArrowDownLeft className="h-4 w-4" />
            </span>
            <div className="flex-1">
              <p className="text-sm font-medium text-white">Deposit</p>
              <p className="text-[11px] text-white/45">Card top-up</p>
            </div>
            <p className="font-mono text-lg font-semibold tabular-nums text-white">
              €250.00
            </p>
          </div>
          <ul className="space-y-2 border-t border-white/10 pt-3">
            {TRACE.map(({ icon: Icon, label, detail }) => (
              <li key={label} className="flex items-center gap-2.5 text-xs">
                <Icon className="h-3.5 w-3.5 text-white/50" />
                <span className="text-white/80">{label}</span>
                <span className="ml-auto text-white/40">{detail}</span>
                <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
              </li>
            ))}
          </ul>
        </figure>
      </div>
    </div>
  );
}

const RegisterScreen: React.FC = () => {
  const [showPw, setShowPw] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const dispatch = useAppDispatch();
  const navigate = useNavigate();

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<FormData>({
    resolver: zodResolver(schema),
  });

  const onSubmit = async (data: FormData) => {
    setIsLoading(true);
    try {
      await dispatch(
        registerUser({
          firstName: data.firstName,
          lastName: data.lastName,
          email: data.email,
          password: data.password,
        }),
      ).unwrap();
      toast.success("Account created! Welcome to Flowlet.");
      navigate("/app");
    } catch (err: unknown) {
      setError("root", {
        message: typeof err === "string" ? err : "Registration failed",
      });
      toast.error("Registration failed. Please try again.");
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen bg-mesh">
      <SignupHero />
      <div className="flex flex-1 items-center justify-center px-5 py-10 sm:px-6 lg:px-12">
        <div className="w-full max-w-[420px] animate-fade-in-up">
          {/* Logo on small screens; the hero shows it on large ones */}
          <div className="mb-8 lg:hidden">
            <BrandLogo />
          </div>

          <div className="mb-7">
            <h1 className="text-2xl font-bold tracking-tight">
              Create your account
            </h1>
            <p className="mt-1.5 text-sm text-muted-foreground">
              Get started with embedded finance in minutes.
            </p>
          </div>

          <form
            onSubmit={handleSubmit(onSubmit)}
            className="space-y-4"
            noValidate
          >
            {errors.root && (
              <Alert variant="destructive" className="animate-fade-in">
                <AlertDescription>{errors.root.message}</AlertDescription>
              </Alert>
            )}

            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="firstName">First name</Label>
                <Input
                  id="firstName"
                  placeholder="Alex"
                  className="h-10"
                  {...register("firstName")}
                />
                {errors.firstName && (
                  <p className="text-xs text-destructive">
                    {errors.firstName.message}
                  </p>
                )}
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="lastName">Last name</Label>
                <Input
                  id="lastName"
                  placeholder="Chen"
                  className="h-10"
                  {...register("lastName")}
                />
                {errors.lastName && (
                  <p className="text-xs text-destructive">
                    {errors.lastName.message}
                  </p>
                )}
              </div>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="email">Email</Label>
              <Input
                id="email"
                type="email"
                placeholder="you@example.com"
                className="h-10"
                {...register("email")}
              />
              {errors.email && (
                <p className="text-xs text-destructive">
                  {errors.email.message}
                </p>
              )}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="password">Password</Label>
              <div className="relative">
                <Input
                  id="password"
                  type={showPw ? "text" : "password"}
                  placeholder="Min. 8 characters"
                  className={`h-10 pr-10 ${errors.password ? "border-destructive" : ""}`}
                  {...register("password")}
                />
                <button
                  type="button"
                  onClick={() => setShowPw((v) => !v)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground transition-colors"
                >
                  {showPw ? (
                    <EyeOff className="h-4 w-4" />
                  ) : (
                    <Eye className="h-4 w-4" />
                  )}
                </button>
              </div>
              {errors.password && (
                <p className="text-xs text-destructive">
                  {errors.password.message}
                </p>
              )}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="confirmPassword">Confirm password</Label>
              <Input
                id="confirmPassword"
                type={showPw ? "text" : "password"}
                placeholder="Repeat password"
                className={`h-10 ${errors.confirmPassword ? "border-destructive" : ""}`}
                {...register("confirmPassword")}
              />
              {errors.confirmPassword && (
                <p className="text-xs text-destructive">
                  {errors.confirmPassword.message}
                </p>
              )}
            </div>

            {/* Trust signals */}
            <div className="rounded-xl bg-secondary/50 px-3.5 py-3 flex items-start gap-2.5">
              <ShieldCheck className="h-4 w-4 text-emerald-500 mt-0.5 shrink-0" />
              <p className="text-xs text-muted-foreground leading-relaxed">
                Your data is encrypted end-to-end. We never sell personal
                information.
              </p>
            </div>

            <Button
              type="submit"
              className="w-full h-10 bg-gradient-brand hover:opacity-90 transition-opacity shadow-md"
              disabled={isLoading}
            >
              {isLoading ? (
                <>
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" /> Creating
                  account…
                </>
              ) : (
                "Create account"
              )}
            </Button>
          </form>

          <p className="mt-6 text-center text-sm text-muted-foreground">
            Already have an account?{" "}
            <Link
              to="/login"
              className="font-medium text-primary hover:underline underline-offset-4"
            >
              Sign in
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
};

export default RegisterScreen;
