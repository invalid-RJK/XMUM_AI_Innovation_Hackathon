import type { SyllabusWeek } from "../../types/domain";

/** Original vs proposed hours per week; click a bar to jump to that week. */
export default function WorkloadChart({ weeks, onPickWeek }: { weeks: SyllabusWeek[]; onPickWeek: (id: string) => void }) {
  const max = Math.max(...weeks.flatMap((w) => [w.hours, w.originalHours]), 1);
  return (
    <section className="card p-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold">Weekly workload</h2>
          <p className="text-sm text-slate-500">Estimated hours per week. Click a week to open it in the schedule.</p>
        </div>
        <div className="flex items-center gap-4 text-xs text-slate-500">
          <Legend cls="bg-slate-300" label="Original" />
          <Legend cls="bg-navy-800" label="Proposed" />
          <Legend cls="bg-indigo-500" label="Changed" />
        </div>
      </div>
      <div className="mt-5 flex h-36 items-end gap-1.5">
        {weeks.map((w) => (
          <button
            key={w.id}
            onClick={() => onPickWeek(w.id)}
            title={`Week ${w.week}: ${w.originalHours}h → ${w.hours}h`}
            className="group flex h-full flex-1 flex-col items-center justify-end"
          >
            <div className="flex h-full w-full items-end justify-center gap-0.5">
              <div className="w-1/2 rounded-t bg-slate-300" style={{ height: `${(w.originalHours / max) * 100}%` }} />
              <div className={`w-1/2 rounded-t ${w.changed ? "bg-indigo-500" : "bg-navy-800"} group-hover:opacity-80`} style={{ height: `${(w.hours / max) * 100}%` }} />
            </div>
            <span className="mt-1 text-[10px] text-slate-500">W{w.week}</span>
          </button>
        ))}
      </div>
    </section>
  );
}

function Legend({ cls, label }: { cls: string; label: string }) {
  return (
    <span className="flex items-center gap-1.5">
      <span className={`size-2.5 rounded-sm ${cls}`} /> {label}
    </span>
  );
}
