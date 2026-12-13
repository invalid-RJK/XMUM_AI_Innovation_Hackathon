import type { SurveyQuestion } from "../../types/domain";

type Answer = number | string | Record<string, number> | undefined;

interface Props {
  question: SurveyQuestion;
  index: number;
  value: Answer;
  onChange: (value: Answer) => void;
  invalid: boolean;
}

/** Renders one survey question (week grid, 1-5 scale, number or free text). */
export default function SurveyQuestionField({ question: q, index, value, onChange, invalid }: Props) {
  return (
    <section className={`card p-6 ${invalid ? "ring-2 ring-rose-300" : ""}`}>
      <p className="label-caps">QUESTION {index + 1}{q.required ? "" : " · OPTIONAL"}</p>
      <h2 className="mt-1 font-semibold">{q.prompt}</h2>

      {q.kind === "week_grid" && (
        <WeekGrid weeks={q.options.weeks ?? []} scale={q.options.scale ?? []} value={(value as Record<string, number>) ?? {}} onChange={onChange} />
      )}
      {q.kind === "likert" && (
        <ScaleButtons scale={q.options.scale ?? []} value={value as number | undefined} onChange={onChange} />
      )}
      {q.kind === "number" && (
        <div className="mt-4 flex items-center gap-3">
          <input
            type="number"
            min={q.options.min}
            max={q.options.max}
            value={value === undefined ? "" : String(value)}
            onChange={(e) => onChange(e.target.value === "" ? undefined : Number(e.target.value))}
            className="field !w-32"
          />
          <span className="text-sm text-slate-500">hours</span>
        </div>
      )}
      {q.kind === "text" && (
        <textarea
          rows={4}
          maxLength={q.options.maxLength}
          value={(value as string) ?? ""}
          onChange={(e) => onChange(e.target.value)}
          className="field mt-4"
          placeholder="Please do not include names, IDs or contact details."
        />
      )}
    </section>
  );
}

function ScaleButtons({ scale, value, onChange, compact = false }: { scale: string[]; value?: number; onChange: (v: number) => void; compact?: boolean }) {
  return (
    <div className={`flex gap-1.5 ${compact ? "" : "mt-4 flex-wrap"}`}>
      {scale.map((label, i) => {
        const score = i + 1;
        const active = value === score;
        return (
          <button
            key={label}
            type="button"
            title={label}
            onClick={() => onChange(score)}
            className={`rounded-xl border text-sm font-medium transition ${compact ? "size-9" : "px-4 py-2.5"} ${
              active ? "border-navy-900 bg-navy-900 text-white" : "border-slate-200 bg-white hover:bg-slate-50"
            }`}
          >
            {compact ? score : `${score} · ${label}`}
          </button>
        );
      })}
    </div>
  );
}

function WeekGrid({
  weeks, scale, value, onChange,
}: {
  weeks: { week: number; topic: string; due: string }[];
  scale: string[];
  value: Record<string, number>;
  onChange: (v: Record<string, number>) => void;
}) {
  return (
    <div className="mt-4">
      <p className="text-xs text-slate-500">1 = {scale[0]} · 5 = {scale[scale.length - 1]}</p>
      <div className="mt-3 divide-y divide-slate-100 rounded-xl border border-slate-200">
        {weeks.map((w) => (
          <div key={w.week} className={`flex flex-wrap items-center justify-between gap-3 px-4 py-3 ${value[String(w.week)] ? "" : "bg-slate-50/60"}`}>
            <div className="min-w-0">
              <p className="text-sm font-semibold">Week {w.week} · {w.topic}</p>
              {w.due && <p className="text-xs text-slate-500">Due: {w.due}</p>}
            </div>
            <ScaleButtons compact scale={scale} value={value[String(w.week)]} onChange={(score) => onChange({ ...value, [String(w.week)]: score })} />
          </div>
        ))}
      </div>
    </div>
  );
}
