import { ChevronDown, Plus, RefreshCw, Trash2 } from "lucide-react";
import type { CourseAssessment } from "../../types/domain";
import { ASSESSMENT_KINDS } from "./assessmentLabels";

interface Props {
  item: CourseAssessment;
  weeks: number;
  open: boolean;
  onToggle: () => void;
  editing: boolean;
  onChange: (patch: Partial<CourseAssessment>) => void;
  onRemove: () => void;
  /** Absent when this person cannot redraft. */
  onRedraft?: () => void;
  busy: boolean;
}

const METHOD_LABELS: Record<CourseAssessment["method"], string> = {
  llm: "Drafted by the AI agent",
  template: "General template",
  edited: "Edited by staff",
};
/** Projects and presentations are marked by their criteria; their questions are asked afterwards. */
const markedByQuestion = (kind: CourseAssessment["kind"]) => kind !== "final_project" && kind !== "presentation";
const sum = (rows: { marks: number }[]) => rows.reduce((n, r) => n + r.marks, 0);

/** One assessment: instructions, questions with answers, marking criteria and marks. */
export default function AssessmentCard({ item: a, weeks, open, onToggle, editing, onChange, onRemove, onRedraft, busy }: Props) {
  const kind = ASSESSMENT_KINDS.find((k) => k.kind === a.kind)!;
  const withMarks = markedByQuestion(a.kind);
  const when = [a.week ? `Week ${a.week}` : "Exam period", a.date].filter(Boolean).join(" · ");
  const setQuestion = (i: number, patch: Partial<CourseAssessment["questions"][number]>) =>
    onChange({ questions: a.questions.map((q, j) => (j === i ? { ...q, ...patch } : q)) });
  const setCriterion = (i: number, patch: Partial<CourseAssessment["criteria"][number]>) =>
    onChange({ criteria: a.criteria.map((c, j) => (j === i ? { ...c, ...patch } : c)) });

  return (
    <article className="card overflow-hidden">
      <button onClick={onToggle} aria-expanded={open} className="flex w-full items-center gap-4 px-6 py-4 text-left hover:bg-slate-50">
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-2">
            <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset ${kind.style}`}>{kind.one}</span>
            <span className="font-semibold">{a.name}</span>
          </span>
          <span className="mt-1 block text-sm text-slate-500">
            {when}
            {a.minutes ? ` · ${a.minutes} min` : ""} · {a.questions.length} question{a.questions.length === 1 ? "" : "s"}
          </span>
        </span>
        <span className="shrink-0 text-right">
          <span className="block font-semibold">{a.marks} marks</span>
          <span className="block text-sm text-slate-500">{a.weight}% of the grade</span>
        </span>
        <ChevronDown className={`size-4 shrink-0 text-slate-400 transition ${open ? "rotate-180" : ""}`} />
      </button>

      {open && (
        <div className="space-y-6 border-t border-slate-200 px-6 py-5 text-sm">
          {editing ? (
            <div className="grid gap-3 sm:grid-cols-6">
              <Field label="Name" className="sm:col-span-3">
                <input value={a.name} maxLength={200} onChange={(e) => onChange({ name: e.target.value })} className="field" />
              </Field>
              <Field label="Week">
                <select value={a.week ?? ""} onChange={(e) => onChange({ week: e.target.value ? Number(e.target.value) : null })} className="field">
                  <option value="">Exam period</option>
                  {Array.from({ length: weeks }, (_, i) => (
                    <option key={i} value={i + 1}>
                      Week {i + 1}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Date" className="sm:col-span-2">
                <input value={a.date} maxLength={40} placeholder="e.g. 7 Oct 2026" onChange={(e) => onChange({ date: e.target.value })} className="field" />
              </Field>
              <Field label="Total marks" className="sm:col-span-2">
                <NumberField value={a.marks} min={1} onChange={(marks) => onChange({ marks })} />
              </Field>
              <Field label="Share of the grade (%)" className="sm:col-span-2">
                <NumberField value={a.weight} onChange={(weight) => onChange({ weight })} />
              </Field>
              <Field label="Minutes (empty for take-home)" className="sm:col-span-2">
                <input type="number" min={1} value={a.minutes ?? ""} onChange={(e) => onChange({ minutes: e.target.value ? Math.round(Number(e.target.value)) : null })} className="field" />
              </Field>
              <Field label="Instructions" className="sm:col-span-6">
                <textarea rows={2} value={a.instructions} onChange={(e) => onChange({ instructions: e.target.value })} className="field" />
              </Field>
              <Field label="Scope (one topic per line)" className="sm:col-span-6">
                <textarea rows={3} value={a.scope.join("\n")} onChange={(e) => onChange({ scope: e.target.value.split("\n") })} className="field" />
              </Field>
            </div>
          ) : (
            <div className="grid gap-5 md:grid-cols-2">
              <div>
                <p className="label-caps mb-1">INSTRUCTIONS</p>
                <p className="whitespace-pre-line text-slate-700">{a.instructions || "None"}</p>
              </div>
              <div>
                <p className="label-caps mb-1">SCOPE</p>
                <ul className="space-y-0.5 text-slate-700">
                  {a.scope.map((s, i) => (
                    <li key={i}>{s}</li>
                  ))}
                </ul>
              </div>
            </div>
          )}

          <div>
            <p className="label-caps mb-2">
              {withMarks ? "QUESTIONS AND ANSWERS" : "QUESTIONS ASKED AFTERWARDS, AND ANSWERS"}
              {withMarks && <Total got={sum(a.questions)} total={a.marks} />}
            </p>
            <ol className="space-y-3">
              {a.questions.map((q, i) => (
                <li key={i} className="rounded-xl border border-slate-200 p-4">
                  <div className="flex items-start gap-3">
                    <span className="pt-0.5 font-semibold text-slate-500">{i + 1}.</span>
                    <div className="min-w-0 flex-1">
                      {editing ? (
                        <textarea rows={2} aria-label={`Question ${i + 1}`} value={q.question} onChange={(e) => setQuestion(i, { question: e.target.value })} className="field" placeholder="Question" />
                      ) : (
                        <p className="whitespace-pre-wrap font-medium">{q.question}</p>
                      )}
                      <div className="mt-2 rounded-lg bg-slate-50 p-3">
                        <p className="label-caps mb-1">ANSWER</p>
                        {editing ? (
                          <textarea rows={3} aria-label={`Answer ${i + 1}`} value={q.answer} onChange={(e) => setQuestion(i, { answer: e.target.value })} className="field" placeholder="Model answer" />
                        ) : (
                          <p className="whitespace-pre-wrap text-slate-700">{q.answer}</p>
                        )}
                      </div>
                    </div>
                    {withMarks && <Marks value={q.marks} editing={editing} onChange={(marks) => setQuestion(i, { marks })} label={`Marks for question ${i + 1}`} />}
                    {editing && <Remove onClick={() => onChange({ questions: a.questions.filter((_, j) => j !== i) })} label={`Remove question ${i + 1}`} />}
                  </div>
                </li>
              ))}
            </ol>
            {editing && <Add onClick={() => onChange({ questions: [...a.questions, { question: "", answer: "", marks: 0 }] })}>Add question</Add>}
          </div>

          <div>
            <p className="label-caps mb-2">
              MARKING CRITERIA
              <Total got={sum(a.criteria)} total={a.marks} />
            </p>
            <ul className="divide-y divide-slate-100 rounded-xl border border-slate-200">
              {a.criteria.map((c, i) => (
                <li key={i} className="flex items-start gap-3 px-4 py-3">
                  <div className="min-w-0 flex-1 space-y-2">
                    {editing ? (
                      <>
                        <input value={c.name} maxLength={200} aria-label={`Criterion ${i + 1}`} onChange={(e) => setCriterion(i, { name: e.target.value })} className="field" placeholder="Criterion" />
                        <input value={c.description} maxLength={1000} aria-label={`Criterion ${i + 1}: what earns full marks`} onChange={(e) => setCriterion(i, { description: e.target.value })} className="field" placeholder="What earns full marks" />
                      </>
                    ) : (
                      <p>
                        <b>{c.name}.</b> <span className="text-slate-600">{c.description}</span>
                      </p>
                    )}
                  </div>
                  <Marks value={c.marks} editing={editing} onChange={(marks) => setCriterion(i, { marks })} label={`Marks for criterion ${i + 1}`} />
                  {editing && <Remove onClick={() => onChange({ criteria: a.criteria.filter((_, j) => j !== i) })} label={`Remove criterion ${i + 1}`} />}
                </li>
              ))}
            </ul>
            {editing && <Add onClick={() => onChange({ criteria: [...a.criteria, { name: "", description: "", marks: 0 }] })}>Add criterion</Add>}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-slate-500">
            <span>{METHOD_LABELS[a.method]}</span>
            {editing ? (
              <button onClick={onRemove} className="inline-flex items-center gap-1.5 font-semibold text-rose-600 hover:underline">
                <Trash2 className="size-4" /> Remove this assessment
              </button>
            ) : (
              onRedraft && (
                <button onClick={onRedraft} disabled={busy} className="btn-ghost !py-2">
                  <RefreshCw className="size-4" /> Redraft with the AI agent
                </button>
              )
            )}
          </div>
        </div>
      )}
    </article>
  );
}

function Field({ label, className = "", children }: { label: string; className?: string; children: React.ReactNode }) {
  return (
    <label className={`block ${className}`}>
      <span className="mb-1 block font-medium">{label}</span>
      {children}
    </label>
  );
}

function NumberField({ value, min = 0, onChange, label }: { value: number; min?: number; onChange: (v: number) => void; label?: string }) {
  return <input type="number" min={min} value={value} aria-label={label} onChange={(e) => onChange(Math.round(Number(e.target.value)))} className="field" />;
}

function Marks({ value, editing, onChange, label }: { value: number; editing: boolean; onChange: (v: number) => void; label: string }) {
  if (!editing) return <span className="shrink-0 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-600">{value} marks</span>;
  return (
    <div className="w-20 shrink-0">
      <NumberField value={value} onChange={onChange} label={label} />
    </div>
  );
}

function Total({ got, total }: { got: number; total: number }) {
  return (
    <span className={`ml-2 tracking-normal ${got === total ? "text-slate-500" : "text-rose-600"}`}>
      {got} of {total} marks
    </span>
  );
}

function Add({ onClick, children }: { onClick: () => void; children: React.ReactNode }) {
  return (
    <button onClick={onClick} className="mt-2 inline-flex items-center gap-1 font-medium text-navy-700 hover:underline">
      <Plus className="size-4" /> {children}
    </button>
  );
}

function Remove({ onClick, label }: { onClick: () => void; label: string }) {
  return (
    <button onClick={onClick} aria-label={label} title={label} className="shrink-0 pt-2 text-slate-400 hover:text-rose-600">
      <Trash2 className="size-4" />
    </button>
  );
}
