/** Small charts for the survey feedback. Numbers come from the analysis; every chart also has a text version. */

interface WeekSharesProps {
  title: string;
  /** Share of respondents (0-1) per week number. */
  shares: Record<string, number>;
  highlighted: number[];
  highlightLabel: string;
  /** Completes "Week 8: 93% of respondents ..." */
  meaning: string;
}

/** One thin column per week, on a fixed 0-100% scale so groups can be compared. */
export function WeekSharesChart({ title, shares, highlighted, highlightLabel, meaning }: WeekSharesProps) {
  const weeks = Object.entries(shares)
    .map(([week, share]) => ({ week: Number(week), pct: Math.round(share * 100) }))
    .sort((a, b) => a.week - b.week);
  if (!weeks.length) return null;
  const peak = weeks.reduce((a, b) => (b.pct > a.pct ? b : a));
  return (
    <figure className="mt-4">
      <figcaption className="flex flex-wrap items-center justify-between gap-x-3 text-xs">
        <span className="font-semibold text-slate-700">{title}</span>
        {highlighted.length > 0 && (
          <span className="flex items-center gap-1.5 text-slate-500">
            <span className="size-2.5 rounded-sm bg-orange-600" /> {highlightLabel}
          </span>
        )}
      </figcaption>
      <div className="mt-5 flex gap-0.5" aria-hidden>
        {weeks.map((w, i) => {
          const on = highlighted.includes(w.week);
          const side = i < weeks.length / 3 ? "left-0" : i > (weeks.length * 2) / 3 ? "right-0" : "left-1/2 -translate-x-1/2";
          return (
            <div key={w.week} className="group relative flex-1">
              <div className="relative flex h-16 items-end justify-center border-b border-slate-300 group-hover:bg-slate-50">
                <div className={`w-full max-w-4 rounded-t ${on ? "bg-orange-600" : "bg-slate-400"}`} style={{ height: `${w.pct}%` }} />
                {w.week === peak.week && peak.pct > 0 && (
                  <span className="absolute text-[10px] font-semibold text-slate-700" style={{ bottom: `calc(${w.pct}% + 1px)` }}>
                    {w.pct}%
                  </span>
                )}
              </div>
              <p className={`mt-1 text-center text-[10px] ${on ? "font-bold text-slate-900" : "text-slate-500"}`}>{w.week}</p>
              <p className={`pointer-events-none absolute bottom-full z-10 mb-1 hidden whitespace-nowrap rounded-lg bg-navy-900 px-2.5 py-1.5 text-xs text-white shadow-lg group-hover:block ${side}`}>
                <b>{w.pct}%</b> {meaning} (week {w.week})
              </p>
            </div>
          );
        })}
      </div>
      <ul className="sr-only">
        {weeks.map((w) => (
          <li key={w.week}>
            Week {w.week}: {w.pct}% {meaning}
          </li>
        ))}
      </ul>
    </figure>
  );
}

/** Where an average sits on the 1-5 answer scale; the middle tick is the neutral answer. */
export function ScaleMarker({ mean, low, high }: { mean: number; low: string; high: string }) {
  const at = Math.min(100, Math.max(0, ((mean - 1) / 4) * 100));
  return (
    <div className="mt-2" aria-hidden title={`${mean} on a scale from 1 (${low}) to 5 (${high})`}>
      <div className="relative mx-1.5 h-3">
        <div className="absolute inset-x-0 top-1/2 h-1 -translate-y-1/2 rounded-full bg-slate-200" />
        <div className="absolute left-1/2 top-0 h-3 w-0.5 -translate-x-1/2 bg-slate-300" />
        <div className="absolute top-0 size-3 -translate-x-1/2 rounded-full bg-navy-800 ring-2 ring-white" style={{ left: `${at}%` }} />
      </div>
      <div className="mt-0.5 flex justify-between text-[10px] text-slate-500">
        <span>{low}</span>
        <span>{high}</span>
      </div>
    </div>
  );
}

/** Length shows `value` against `max`. The number itself is always printed next to it. */
export function ShareBar({ value, max }: { value: number; max: number }) {
  return (
    <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-200" aria-hidden>
      <div className="h-full rounded-full bg-navy-800" style={{ width: `${max ? Math.min(100, (value / max) * 100) : 0}%` }} />
    </div>
  );
}
