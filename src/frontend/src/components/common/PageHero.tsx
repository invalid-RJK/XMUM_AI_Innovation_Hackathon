import type { ReactNode } from "react";

interface Props {
  eyebrow: string;
  title: ReactNode;
  subtitle?: ReactNode;
  stats?: { value: ReactNode; label: string }[];
  /** Right-aligned slot (buttons, badges). */
  aside?: ReactNode;
}

/** Navy gradient banner shared by every page (inquiry-dashboard-template.png). */
export default function PageHero({ eyebrow, title, subtitle, stats, aside }: Props) {
  return (
    <section className="hero-surface px-6 py-8 sm:px-10 sm:py-10">
      <HeroGlow />
      <div className="relative flex flex-wrap items-end justify-between gap-6">
        <div className="min-w-0">
          <p className="eyebrow">
            <span className="size-1.5 rounded-full bg-rose-400" /> {eyebrow}
          </p>
          <h1 className="mt-3 text-3xl font-bold tracking-tight sm:text-4xl">{title}</h1>
          {subtitle && <p className="mt-3 max-w-2xl text-white/80">{subtitle}</p>}
          {stats && (
            <div className="mt-8 flex flex-wrap gap-x-10 gap-y-5">
              {stats.map((s) => (
                <div key={s.label}>
                  <p className="text-3xl font-bold">{s.value}</p>
                  <p className="mt-1 text-xs tracking-widest text-white/70">{s.label}</p>
                </div>
              ))}
            </div>
          )}
        </div>
        {aside && <div className="flex shrink-0 items-center gap-3">{aside}</div>}
      </div>
    </section>
  );
}

export function HeroGlow() {
  return (
    <>
      <div className="pointer-events-none absolute -right-20 -top-20 size-96 rounded-full bg-rose-300/20 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-24 left-1/2 size-72 rounded-full bg-amber-200/15 blur-3xl" />
    </>
  );
}
