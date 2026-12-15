import { useCallback, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ChevronRight, Eye, EyeOff } from "lucide-react";
import { api } from "../api/apiClient";
import { ROLE_LABELS, signIn } from "../state/sessionStore";
import type { SignInOptions, StaffUser } from "../types/domain";
import { useApiResource } from "../hooks/useApiResource";
import { HeroGlow } from "../components/common/PageHero";
import { BrandMark } from "../components/layout/AppShellLayout";
import TypewriterText from "../components/common/TypewriterText";

const HERO_LINES = ["Balance the load,", "not the blame."];

/** Only same-app paths (e.g. a lecturer survey link), never another site. */
export function safeNext(next: string | null): string {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : "/";
}

/**
 * Staff sign-in (admin, lecturer, head of department, registrar). Layout follows
 * sign-in-page-template.png; colours and type follow the dashboard design system.
 * Students never sign in; the demo-account quick fill appears only when the backend
 * allows it (never on a public deployment).
 */
export default function SignInPage() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));
  const { data: options } = useApiResource<SignInOptions>("/api/auth/options");
  const demoAccounts = options?.demoAccounts ?? [];
  const demoPassword = options?.demoPassword ?? "";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [taglineVisible, setTaglineVisible] = useState(false);
  const showTagline = useCallback(() => setTaglineVisible(true), []);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const res = await api.post<{ token: string; user: StaffUser }>("/api/auth/login", { email, password });
      signIn(res.token, res.user);
      navigate(next, { replace: true });
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid min-h-screen place-items-center bg-slate-50 p-6">
      <div className="card grid w-full max-w-6xl overflow-hidden p-3 md:grid-cols-2">
        <div className="hero-surface hidden min-h-[38rem] md:block">
          <HeroGlow />
          <div className="relative flex h-full flex-col items-center justify-center p-6 text-center font-mono lg:p-10">
            <h2 className="text-2xl font-bold leading-tight tracking-tight lg:text-4xl xl:text-5xl">
              <TypewriterText lines={HERO_LINES} onDone={showTagline} />
            </h2>
            {/* Always rendered (invisible until typed), so the centred headline never jumps. */}
            <p
              className={`mx-auto mt-6 max-w-sm text-sm leading-relaxed text-white/80 ${taglineVisible ? "animate-rise-in" : "invisible"}`}
            >
              Listen to students and lecturers, find the overloaded weeks, and propose a fairer semester before it
              starts hurting.
            </p>
          </div>
        </div>

        <div className="flex flex-col px-8 py-8 sm:px-14">
          <div className="flex justify-center">
            <BrandMark light={false} />
          </div>
          <form onSubmit={submit} className="mx-auto my-auto w-full max-w-sm py-8">
            <h1 className="text-center text-4xl font-bold tracking-tight">Welcome back</h1>
            <p className="mt-3 text-center text-sm text-slate-500">Enter your email and password to access your account</p>

            <label className="mt-8 block text-sm font-medium">Email</label>
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Enter your email" className="field mt-2 !py-3" />

            <label className="mt-5 block text-sm font-medium">Password</label>
            <div className="relative mt-2">
              <input
                type={showPassword ? "text" : "password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your password"
                className="field !py-3 pr-11"
              />
              <button
                type="button"
                onClick={() => setShowPassword(!showPassword)}
                className="absolute inset-y-0 right-3 text-slate-500"
                aria-label={showPassword ? "Hide password" : "Show password"}
              >
                {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
              </button>
            </div>

            {error && <p className="mt-3 text-sm text-rose-600">{error}</p>}
            <button disabled={busy} className="btn-primary mt-7 w-full">{busy ? "Signing in..." : "Sign In"}</button>

            {demoAccounts.length > 0 && (
              <div className="mt-7 rounded-xl bg-slate-50 p-4">
                <p className="label-caps">DEMO ACCOUNTS · PASSWORD {demoPassword}</p>
                <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2 md:grid-cols-1 lg:grid-cols-2">
                  {demoAccounts.map((a) => (
                    <button
                      key={a.email}
                      type="button"
                      onClick={() => {
                        setEmail(a.email);
                        setPassword(demoPassword);
                      }}
                      className="chip text-left"
                    >
                      <span className="block font-semibold">{ROLE_LABELS[a.role]}</span>
                      <span className="text-slate-500">{a.email}</span>
                    </button>
                  ))}
                </div>
              </div>
            )}
            <Link
              to="/surveys"
              className="mt-6 flex items-center justify-between rounded-xl border border-slate-200 px-4 py-3 text-sm hover:bg-slate-50"
            >
              <span>
                <span className="block font-semibold">Student?</span>
                <span className="text-slate-500">Answer an open workload survey. No sign-in, fully anonymous.</span>
              </span>
              <ChevronRight className="size-4 shrink-0 text-slate-400" />
            </Link>
          </form>
        </div>
      </div>
    </div>
  );
}
