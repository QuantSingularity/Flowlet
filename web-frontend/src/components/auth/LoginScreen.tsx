import { zodResolver } from "@hookform/resolvers/zod";
import {
  Eye,
  EyeOff,
  Loader2,
  ShieldCheck,
  Zap,
  TrendingUp,
} from "lucide-react";
import React, { useEffect, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { safeNext } from "@/lib/api/session";
import { toast } from "sonner";
import { z } from "zod";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAppDispatch } from "@/hooks/redux";
import { loginUser } from "@/store/authSlice";
import { authService, type DemoAccount } from "@/lib/api/authService";
import BrandLogo from "@/components/brand/BrandLogo";

const loginSchema = z.object({
  email: z.string().email("Please enter a valid email address"),
  password: z.string().min(6, "Password must be at least 6 characters"),
  rememberMe: z.boolean().optional(),
});
type LoginFormData = z.infer<typeof loginSchema>;

const features = [
  {
    icon: ShieldCheck,
    title: "Bank-grade security",
    desc: "AES-256 encryption & MFA",
  },
  { icon: Zap, title: "Instant transfers", desc: "Move money in seconds" },
  {
    icon: TrendingUp,
    title: "AI-powered insights",
    desc: "Smarter financial decisions",
  },
];

const LoginScreen: React.FC = () => {
  const [showPassword, setShowPassword] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [demoAccounts, setDemoAccounts] = useState<DemoAccount[]>([]);
  const [demoBusy, setDemoBusy] = useState<string | null>(null);
  const dispatch = useAppDispatch();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));

  const {
    register,
    handleSubmit,
    control,
    formState: { errors },
    setError,
  } = useForm<LoginFormData>({
    resolver: zodResolver(loginSchema),
    defaultValues: {
      email: "",
      password: "",
      rememberMe: false,
    },
  });

  useEffect(() => {
    let alive = true;
    authService.getDemoAccounts().then((a) => alive && setDemoAccounts(a));
    return () => {
      alive = false;
    };
  }, []);

  const signInAsDemo = async (account: DemoAccount) => {
    setDemoBusy(account.key);
    try {
      await dispatch(
        loginUser({ email: account.email, password: account.password }),
      ).unwrap();
      toast.success(`Signed in as ${account.label.toLowerCase()}`);
      navigate(next);
    } catch (error: unknown) {
      setError("root", {
        message: typeof error === "string" ? error : "Demo sign-in failed",
      });
    } finally {
      setDemoBusy(null);
    }
  };

  const onSubmit = async (data: LoginFormData) => {
    setIsLoading(true);
    try {
      await dispatch(loginUser(data)).unwrap();
      toast.success("Welcome back!");
      navigate(next);
    } catch (error: unknown) {
      setError("root", {
        message: typeof error === "string" ? error : "Login failed",
      });
      toast.error("Login failed. Please check your credentials.");
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex bg-mesh">
      {/* ── Left panel ── */}
      <div
        className="hidden lg:flex lg:w-[52%] flex-col justify-between p-12 relative overflow-hidden"
        style={{ background: "hsl(var(--sidebar-background))" }}
      >
        {/* Background orbs */}
        <div
          className="absolute -top-32 -left-32 h-96 w-96 rounded-full opacity-20"
          style={{
            background:
              "radial-gradient(circle, hsl(var(--primary)) 0%, transparent 70%)",
          }}
        />
        <div
          className="absolute -bottom-24 -right-24 h-80 w-80 rounded-full opacity-15"
          style={{
            background:
              "radial-gradient(circle, hsl(250 80% 75%) 0%, transparent 70%)",
          }}
        />

        {/* Logo */}
        <div className="relative z-10">
          <BrandLogo size="lg" tone="light" />
        </div>

        {/* Hero text */}
        <div className="relative z-10 space-y-10">
          <div className="space-y-4">
            <div className="inline-flex items-center gap-2 rounded-full bg-white/10 px-3.5 py-1.5 text-xs font-medium text-white/80">
              <div className="h-1.5 w-1.5 rounded-full bg-green-400 pulse-dot" />
              Embedded Finance Platform
            </div>
            <h1 className="text-5xl font-bold text-white leading-[1.12] tracking-tight">
              The future of <span className="text-gradient">embedded</span>
              <br />
              finance is here
            </h1>
            <p className="text-base text-white/55 leading-relaxed max-w-sm">
              Build, scale and manage financial products with the infrastructure
              trusted by modern fintech teams.
            </p>
          </div>

          {/* Feature pills */}
          <div className="space-y-3">
            {features.map(({ icon: Icon, title, desc }) => (
              <div
                key={title}
                className="flex items-center gap-4 rounded-2xl bg-white/8 px-4 py-3.5 backdrop-blur-sm border border-white/8"
              >
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-brand/80">
                  <Icon className="h-4 w-4 text-white" />
                </div>
                <div>
                  <p className="text-sm font-medium text-white">{title}</p>
                  <p className="text-xs text-white/50">{desc}</p>
                </div>
              </div>
            ))}
          </div>

          {/* Social proof */}
          <div className="flex items-center gap-6">
            {[
              ["Double-entry", "Ledger"],
              ["Idempotent", "Payments API"],
              ["Explained", "Fraud decisions"],
            ].map(([val, label]) => (
              <div key={label}>
                <p className="text-2xl font-bold text-white tabular-nums">
                  {val}
                </p>
                <p className="text-xs text-white/45 mt-0.5">{label}</p>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* ── Right panel - form ── */}
      <div className="flex flex-1 items-center justify-center px-6 py-12 lg:px-12">
        <div className="w-full max-w-[400px] animate-fade-in-up">
          {/* Mobile logo */}
          <div className="mb-8 lg:hidden">
            <BrandLogo />
          </div>

          <div className="mb-8">
            <h2 className="text-2xl font-bold tracking-tight">Welcome back</h2>
            <p className="mt-1.5 text-sm text-muted-foreground">
              Sign in to your account to continue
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

            {/* Email */}
            <div className="space-y-1.5">
              <Label htmlFor="email" className="text-sm font-medium">
                Email
              </Label>
              <Input
                id="email"
                type="email"
                placeholder="you@example.com"
                autoComplete="email"
                className={`h-10 ${errors.email ? "border-destructive focus-visible:ring-destructive" : ""}`}
                {...register("email")}
              />
              {errors.email && (
                <p className="text-xs text-destructive">
                  {errors.email.message}
                </p>
              )}
            </div>

            {/* Password */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <Label htmlFor="password" className="text-sm font-medium">
                  Password
                </Label>
                <Link
                  to="/forgot-password"
                  className="text-xs text-primary hover:underline underline-offset-4"
                >
                  Forgot password?
                </Link>
              </div>
              <div className="relative">
                <Input
                  id="password"
                  type={showPassword ? "text" : "password"}
                  placeholder="••••••••"
                  autoComplete="current-password"
                  className={`h-10 pr-10 ${errors.password ? "border-destructive" : ""}`}
                  {...register("password")}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground transition-colors"
                >
                  {showPassword ? (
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

            {/* Remember me */}
            <div className="flex items-center gap-2.5 pt-1">
              <Controller
                name="rememberMe"
                control={control}
                render={({ field }) => (
                  <Checkbox
                    id="rememberMe"
                    checked={field.value ?? false}
                    onCheckedChange={field.onChange}
                    className="h-4 w-4"
                  />
                )}
              />
              <Label
                htmlFor="rememberMe"
                className="text-sm font-normal text-muted-foreground cursor-pointer"
              >
                Keep me signed in
              </Label>
            </div>

            <Button
              type="submit"
              className="w-full h-10 bg-gradient-brand hover:opacity-90 transition-opacity shadow-md"
              disabled={isLoading}
            >
              {isLoading ? (
                <>
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" /> Signing in…
                </>
              ) : (
                "Sign in"
              )}
            </Button>
          </form>

          {demoAccounts.length > 0 && (
            <section
              aria-labelledby="demo-heading"
              className="mt-6 rounded-xl border border-dashed border-primary/40 bg-primary/5 p-4"
            >
              <div className="mb-3 flex items-baseline justify-between gap-2">
                <h3 id="demo-heading" className="text-sm font-semibold">
                  Explore the demo
                </h3>
                <span className="text-[11px] text-muted-foreground">
                  Sandbox data · development only
                </span>
              </div>
              <div className="space-y-2">
                {demoAccounts.map((a) => (
                  <button
                    key={a.key}
                    type="button"
                    onClick={() => signInAsDemo(a)}
                    disabled={demoBusy !== null || isLoading}
                    className="flex w-full items-center justify-between gap-3 rounded-lg border border-border bg-background px-3 py-2.5 text-left transition-colors hover:border-primary/60 hover:bg-primary/5 disabled:opacity-60"
                  >
                    <span className="min-w-0">
                      <span className="block text-sm font-medium">
                        Sign in as {a.label.toLowerCase()}
                      </span>
                      <span className="block text-xs text-muted-foreground">
                        {a.description}
                      </span>
                      <span className="mt-1 block break-all font-mono text-[11px] text-muted-foreground">
                        {a.email} · {a.password}
                      </span>
                    </span>
                    {demoBusy === a.key ? (
                      <Loader2 className="h-4 w-4 shrink-0 animate-spin" />
                    ) : (
                      <span className="shrink-0 text-xs font-medium text-primary">
                        Sign in →
                      </span>
                    )}
                  </button>
                ))}
              </div>
            </section>
          )}

          <p className="mt-6 text-center text-sm text-muted-foreground">
            Don't have an account?{" "}
            <Link
              to="/register"
              className="font-medium text-primary hover:underline underline-offset-4"
            >
              Create account
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
};

export default LoginScreen;
