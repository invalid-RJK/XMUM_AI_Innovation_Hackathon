import { CalendarClock, ChevronDown, Clock, Plus, Trash2 } from "lucide-react";
import type { Assessment, AssessmentKind, SyllabusDocument, SyllabusWeek } from "../../types/domain";

type ScheduleView = "proposed" | "original";

interface Props {
  document: SyllabusDocument;
  editing: boolean;
  view: ScheduleView;
  onViewChange: (v: ScheduleView) => void;
  expandedWeek: string | null;
  onExpand: (id: string | null) => void;
  onChange: (patch: Partial<SyllabusDocument>) => void;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

const KIND_LABELS: Record<AssessmentKind, string> = {
  quiz: "Quiz",
  midterm: "Midterm",
  assignment: "Assignment",
  final_project: "Final project",
  final_exam: "Final exam",
  other: "Other",
};
const KIND_STYLES: Record<AssessmentKind, string> = {
  quiz: "bg-sky-50 text-sky-700 ring-sky-200",
  midterm: "bg-amber-50 text-amber-800 ring-amber-200",
  assignment: "bg-indigo-50 text-indigo-700 ring-indigo-200",
  final_project: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  final_exam: "bg-rose-50 text-rose-700 ring-rose-200",
  other: "bg-slate-100 text-slate-600 ring-slate-200",
};

/**
 * The syllabus itself: structure from syllabus-document-template.png, visuals
 * from the dashboard design system. Read-only or inline-editable.
 */
export default function SyllabusDocumentEditor({ document: s, editing, view, onViewChange, expandedWeek, onExpand, onChange }: Props) {
  const changedCount = s.weeks.filter((w) => w.changed).length;
  const assessments = s.assessments ?? [];
  const patchWeek = (id: string, p: Partial<SyllabusWeek>) => onChange({ weeks: s.weeks.map((w) => (w.id === id ? { ...w, ...p } : w)) });
  const patchAssessment = (id: string, p: Partial<Assessment>) =>
    onChange({
      assessments: assessments.map((a) => (a.id === id ? { ...a, ...p } : a)),
      ...(id === "final-exam" && p.date !== undefined ? { finalExam: p.date } : {}),
    });
  const original = view === "original" && !editing;
  const weekOf = (a: Assessment) => (original ? a.originalWeek : a.week);
  const dateOf = (a: Assessment) => (original ? a.originalDate : a.date);

  return (
    <section className={`card overflow-hidden ${editing ? "ring-2 ring-indigo-300" : ""}`}>
      <div className="border-b border-slate-200 px-8 py-6">
        <p className="label-caps">COURSE</p>
        <Editable editing={editing} value={s.courseName} onChange={(v) => onChange({ courseName: v })} className="mt-1 text-2xl font-bold" />
        <div className="mt-2 flex flex-wrap items-center gap-x-6 gap-y-1 text-sm text-slate-600">
          <span className="flex items-center gap-2">
            <span className="text-slate-400">Location</span>
            <Editable editing={editing} value={s.location} onChange={(v) => onChange({ location: v })} className="font-medium" />
          </span>
          <span>
            <span className="text-slate-400">Intake</span> <span className="font-medium">{s.intake}</span>
          </span>
          <span className="flex items-center gap-2">
            <span className="text-slate-400">Classes</span>
            {editing ? (
              <span className="flex items-center gap-1">
                <NumberInput value={s.classesPerWeek} min={1} max={7} onChange={(v) => onChange({ classesPerWeek: v })} label="Classes per week" />
                <span>per week ×</span>
                <NumberInput value={s.classMinutes} min={15} max={480} step={15} onChange={(v) => onChange({ classMinutes: v })} label="Minutes per class" />
                <span>min</span>
              </span>
            ) : (
              <span className="font-medium">{classText(s)}</span>
            )}
          </span>
          <span>
            <span className="text-slate-400">Code</span>{" "}
            <code className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs">{s.courseCode}</code>
          </span>
        </div>
      </div>

      <div className="grid gap-8 px-8 py-6 md:grid-cols-3">
        <div className="md:col-span-3">
          <SectionTitle>Purpose of the Course</SectionTitle>
          <Editable editing={editing} multiline value={s.purpose} onChange={(v) => onChange({ purpose: v })} className="text-slate-700" />
        </div>
        <div className="md:col-span-2">
          <SectionTitle>Specific Objectives</SectionTitle>
          <EditableList editing={editing} items={s.objectives} onChange={(objectives) => onChange({ objectives })} bullet addLabel="Add objective" />
        </div>
        <div>
          <SectionTitle>Text</SectionTitle>
          <EditableList editing={editing} items={s.texts} onChange={(texts) => onChange({ texts })} addLabel="Add book" />
        </div>
      </div>

      <div className="border-t border-slate-200 px-8 py-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <SectionTitle>Schedule of Topics</SectionTitle>
          {!editing && (
            <div className="inline-flex rounded-full border border-slate-200 bg-white p-1 text-sm">
              {(["proposed", "original"] as ScheduleView[]).map((v) => (
                <button key={v} onClick={() => onViewChange(v)} className={`rounded-full px-4 py-1.5 font-medium capitalize ${view === v ? "bg-navy-900 text-white" : "text-slate-600"}`}>
                  {v}
                  {v === "proposed" && changedCount > 0 && (
                    <span className={`ml-2 rounded-full px-1.5 text-[11px] ${view === v ? "bg-white/20" : "bg-slate-100"}`}>{changedCount}</span>
                  )}
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="mt-4 space-y-3">
          {s.weeks.map((w) => {
            const inWeek = assessments.filter((a) => weekOf(a) === w.week);
            const hours = view === "original" ? w.originalHours : w.hours;
            const highlight = view === "proposed" && w.changed;
            const isOpen = expandedWeek === w.id && !editing;
            return (
              <div
                key={w.id}
                id={`week-${w.id}`}
                onClick={() => !editing && onExpand(isOpen ? null : w.id)}
                className={`relative flex overflow-hidden rounded-2xl border transition ${highlight ? "border-indigo-200 bg-indigo-50/40" : "border-slate-200 bg-white"} ${
                  !editing ? "cursor-pointer hover:shadow-md" : ""
                }`}
              >
                {highlight && <span className="absolute inset-y-0 left-0 w-1.5 bg-indigo-500" />}
                <div className="flex w-36 shrink-0 flex-col items-center justify-center border-r border-slate-200 px-3 py-4">
                  <p className="label-caps">WEEK {w.week}</p>
                  {editing ? (
                    <Editable editing value={w.date} onChange={(v) => patchWeek(w.id, { date: v })} className="mt-2 text-center text-sm" />
                  ) : (
                    <DateParts date={w.date} />
                  )}
                </div>
                <div className="min-w-0 flex-1 px-5 py-4">
                  <div className="flex items-start justify-between gap-4">
                    <div className="min-w-0 flex-1 space-y-1">
                      <Editable editing={editing} value={original ? (w.originalTopic ?? w.topic) : w.topic} onChange={(v) => patchWeek(w.id, { topic: v })} className="font-semibold" />
                      <div className="flex flex-wrap items-center gap-1.5 pt-1">
                        <span className="inline-flex items-center gap-1 text-xs text-slate-500">
                          <Clock className="size-3.5" /> {s.classesPerWeek} × {s.classMinutes} min
                        </span>
                        {inWeek.map((a) => (
                          <KindChip key={a.id} kind={a.kind} text={`${a.name} · ${dateOf(a)}`} />
                        ))}
                      </div>
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                      {highlight && <span className="rounded-full bg-indigo-100 px-2.5 py-1 text-xs font-semibold text-indigo-700">Changed</span>}
                      {editing ? (
                        <label className="flex items-center gap-1 text-xs text-slate-500">
                          <input
                            type="number"
                            min={0}
                            value={w.hours}
                            onChange={(e) => patchWeek(w.id, { hours: Number(e.target.value) })}
                            onClick={(e) => e.stopPropagation()}
                            className="field !w-16 !px-2 !py-1 text-right"
                          />
                          h
                        </label>
                      ) : (
                        <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-600">{hours}h</span>
                      )}
                      {!editing && <ChevronDown className={`size-4 text-slate-400 transition ${isOpen ? "rotate-180" : ""}`} />}
                    </div>
                  </div>
                  {isOpen && (
                    <div className="mt-3 rounded-xl bg-slate-50 p-4 text-sm text-slate-600">
                      <p>
                        Workload: <b>{w.originalHours}h</b> originally → <b>{w.hours}h</b> proposed.
                      </p>
                      {w.originalTopic && w.originalTopic !== w.topic && (
                        <p className="mt-1">
                          Topic: <b>{w.originalTopic}</b> originally → <b>{w.topic}</b> proposed.
                        </p>
                      )}
                      {assessments
                        .filter((a) => a.week !== a.originalWeek && (a.week === w.week || a.originalWeek === w.week))
                        .map((a) => (
                          <p key={a.id} className="mt-1">
                            <i>{a.name}</i> moves from week {a.originalWeek} ({a.originalDate}) to week {a.week} ({a.date}).
                          </p>
                        ))}
                      <p className="mt-1">{w.rationale ?? (w.changed ? "Edited by staff." : "No change proposed for this week.")}</p>
                    </div>
                  )}
                </div>
              </div>
            );
          })}

          <div className="flex overflow-hidden rounded-2xl border border-navy-900 bg-navy-900 text-white">
            <div className="flex w-36 shrink-0 flex-col items-center justify-center border-r border-white/15 px-3 py-4">
              <p className="text-[11px] font-semibold tracking-widest text-white/60">EXAM</p>
              <DateParts date={s.finalExam} light />
            </div>
            <div className="flex flex-col justify-center px-5 py-4">
              <p className="font-semibold">Final Exam</p>
              <p className="text-sm text-white/60">Exam period{editing ? " · edit the date in the assessment schedule below" : ""}</p>
            </div>
          </div>
        </div>
      </div>

      <AssessmentSchedule
        assessments={assessments}
        weeks={s.weeks}
        editing={editing}
        original={original}
        method={s.assessmentMethod}
        onPatch={patchAssessment}
      />
    </section>
  );
}

function classText(s: SyllabusDocument) {
  if (!s.classesPerWeek || !s.classMinutes) return "Not set";
  return `${s.classesPerWeek} class${s.classesPerWeek === 1 ? "" : "es"} a week · ${s.classMinutes} min each`;
}

function KindChip({ kind, text }: { kind: AssessmentKind; text: string }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${KIND_STYLES[kind]}`}>
      <span className="font-semibold">{KIND_LABELS[kind]}</span> {text}
    </span>
  );
}

/** Assessments that carry proposed topics; for the others the scope is enough. */
const TOPIC_LABELS: Partial<Record<AssessmentKind, string>> = {
  midterm: "Exam topics",
  assignment: "Assignment topics",
  final_project: "Proposed project topics",
  final_exam: "Exam topics",
};

const KIND_ORDER: AssessmentKind[] = ["quiz", "midterm", "assignment", "final_project", "final_exam", "other"];

/** Dated assessments with their scope, topics and details: quizzes, midterms, assignments, final project, final exam. */
function AssessmentSchedule({
  assessments,
  weeks,
  editing,
  original,
  method,
  onPatch,
}: {
  assessments: Assessment[];
  weeks: SyllabusWeek[];
  editing: boolean;
  original: boolean;
  method?: "llm" | "rule-based";
  onPatch: (id: string, p: Partial<Assessment>) => void;
}) {
  const week = (a: Assessment) => (original ? a.originalWeek : a.week);
  const sorted = [...assessments].sort((a, b) => (week(a) ?? 99) - (week(b) ?? 99) || KIND_ORDER.indexOf(a.kind) - KIND_ORDER.indexOf(b.kind));
  const counts = KIND_ORDER.map((k) => [k, assessments.filter((a) => a.kind === k).length] as const).filter(([, n]) => n > 0);

  return (
    <div className="border-t border-slate-200 px-8 py-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <SectionTitle>Assessment Schedule</SectionTitle>
        <div className="flex flex-wrap gap-1.5">
          {counts.map(([k, n]) => (
            <KindChip key={k} kind={k} text={String(n)} />
          ))}
        </div>
      </div>
      <p className="-mt-1 mb-4 text-sm text-slate-500">
        Dates follow the proposed weeks: tests in the last class of the week, written work due on Friday.
        {method === "llm" ? " Scope, topics and details drafted by the AI agent; review them." : " Scope, topics and details drafted from the course topics; review them."}
      </p>
      {sorted.length === 0 && <p className="text-sm text-slate-500">This syllabus has no assessments.</p>}
      <div className="space-y-3">
        {sorted.map((a) => {
          const highlight = !original && a.changed;
          const topicLabel = TOPIC_LABELS[a.kind];
          return (
            <div key={a.id} className={`rounded-2xl border p-5 ${highlight ? "border-indigo-200 bg-indigo-50/40" : "border-slate-200 bg-white"}`}>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset ${KIND_STYLES[a.kind]}`}>{KIND_LABELS[a.kind]}</span>
                    <p className="font-semibold">{a.name}</p>
                    {highlight && <span className="rounded-full bg-indigo-100 px-2.5 py-0.5 text-xs font-semibold text-indigo-700">Changed</span>}
                  </div>
                  {highlight && a.originalWeek !== a.week && (
                    <p className="mt-1 text-xs text-slate-500">
                      Originally week {a.originalWeek}, {a.originalDate}
                    </p>
                  )}
                </div>
                <div className="flex shrink-0 items-center gap-2 text-sm">
                  <CalendarClock className="size-4 text-slate-400" />
                  {editing ? (
                    <>
                      {a.kind !== "final_exam" && (
                        <select
                          value={a.week ?? ""}
                          onChange={(e) => onPatch(a.id, { week: Number(e.target.value) })}
                          className="field !w-auto !px-2 !py-1"
                          aria-label={`Week of ${a.name}`}
                        >
                          {weeks.map((w) => (
                            <option key={w.id} value={w.week}>
                              Week {w.week}
                            </option>
                          ))}
                        </select>
                      )}
                      <input value={a.date} onChange={(e) => onPatch(a.id, { date: e.target.value })} className="field !w-32 !px-2 !py-1" aria-label={`Date of ${a.name}`} />
                    </>
                  ) : (
                    <span className="font-medium">
                      {week(a) ? `Week ${week(a)} · ` : "Exam period · "}
                      {original ? a.originalDate : a.date}
                    </span>
                  )}
                </div>
              </div>

              <div className="mt-3 grid gap-4 text-sm md:grid-cols-2">
                <div>
                  <p className="label-caps mb-1">SCOPE</p>
                  {editing ? (
                    <LinesInput value={a.scope} onChange={(scope) => onPatch(a.id, { scope })} placeholder="One topic per line" />
                  ) : a.scope.length ? (
                    <ul className="space-y-0.5 text-slate-700">
                      {a.scope.map((x, i) => (
                        <li key={i}>{x}</li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-slate-400">Not set</p>
                  )}
                </div>
                <div className="space-y-3">
                  {topicLabel && (
                    <div>
                      <p className="label-caps mb-1">{topicLabel.toUpperCase()}</p>
                      {editing ? (
                        <LinesInput value={a.topics} onChange={(topics) => onPatch(a.id, { topics })} placeholder="One topic per line" />
                      ) : a.topics.length ? (
                        <ol className="list-decimal space-y-0.5 pl-5 text-slate-700">
                          {a.topics.map((t, i) => (
                            <li key={i}>{t}</li>
                          ))}
                        </ol>
                      ) : (
                        <p className="text-slate-400">Not set</p>
                      )}
                    </div>
                  )}
                  <div>
                    <p className="label-caps mb-1">DETAILS</p>
                    <Editable editing={editing} multiline value={a.details} onChange={(details) => onPatch(a.id, { details })} className="text-slate-700" />
                  </div>
                </div>
              </div>
            </div>
          );
        })}
      </div>
      {editing && <p className="mt-3 text-xs text-slate-500">Moving an assessment to another week moves up to 3 hours of workload with it; the date is recalculated on save unless you change it.</p>}
    </div>
  );
}

function LinesInput({ value, onChange, placeholder }: { value: string[]; onChange: (v: string[]) => void; placeholder: string }) {
  return (
    <textarea
      rows={Math.max(2, Math.min(8, value.length + 1))}
      value={value.join("\n")}
      placeholder={placeholder}
      onChange={(e) => onChange(e.target.value.split("\n"))}
      className="field !px-3 !py-1.5 text-sm"
    />
  );
}

function NumberInput({ value, min, max, step = 1, onChange, label }: { value: number; min: number; max: number; step?: number; onChange: (v: number) => void; label: string }) {
  return (
    <input
      type="number"
      min={min}
      max={max}
      step={step}
      value={value}
      aria-label={label}
      onChange={(e) => onChange(Number(e.target.value))}
      className="field !w-20 !px-2 !py-1 text-right"
    />
  );
}

function DateParts({ date, light = false }: { date: string; light?: boolean }) {
  const [d, m, y] = date.split(" ");
  if (!d || !MONTHS.includes(m) || !y) return <p className="mt-2 text-sm font-semibold">{date}</p>;
  return (
    <div className="mt-1 text-center">
      <p className={`text-xs font-semibold ${light ? "text-rose-300" : "text-rose-500"}`}>{m.toUpperCase()}</p>
      <p className="text-2xl font-bold leading-none">{d}</p>
      <p className={`mt-1 text-xs ${light ? "text-white/60" : "text-slate-500"}`}>{y}</p>
    </div>
  );
}

function SectionTitle({ children }: { children: React.ReactNode }) {
  return <h3 className="mb-3 text-lg font-semibold">{children}</h3>;
}

function Editable({ editing, value, onChange, className = "", multiline = false }: { editing: boolean; value: string; onChange: (v: string) => void; className?: string; multiline?: boolean }) {
  if (!editing) return <p className={className}>{value}</p>;
  const cls = `field !px-3 !py-1.5 ${className}`;
  const stop = (e: React.MouseEvent) => e.stopPropagation();
  return multiline ? (
    <textarea value={value} rows={3} onClick={stop} onChange={(e) => onChange(e.target.value)} className={cls} />
  ) : (
    <input value={value} onClick={stop} onChange={(e) => onChange(e.target.value)} className={cls} />
  );
}

function EditableList({ editing, items, onChange, bullet = false, addLabel }: { editing: boolean; items: string[]; onChange: (items: string[]) => void; bullet?: boolean; addLabel: string }) {
  return (
    <ul className="space-y-2 text-slate-700">
      {items.map((item, i) => (
        <li key={i} className="flex items-center gap-3">
          {bullet && <span className="size-2 shrink-0 rounded-full bg-navy-800" />}
          {editing ? (
            <>
              <Editable editing value={item} onChange={(v) => onChange(items.map((x, j) => (j === i ? v : x)))} />
              <button onClick={() => onChange(items.filter((_, j) => j !== i))} className="text-slate-400 hover:text-rose-600" aria-label="Remove">
                <Trash2 className="size-4" />
              </button>
            </>
          ) : (
            <span>{item}</span>
          )}
        </li>
      ))}
      {editing && (
        <li>
          <button onClick={() => onChange([...items, ""])} className="flex items-center gap-1 text-sm font-medium text-navy-700 hover:underline">
            <Plus className="size-4" /> {addLabel}
          </button>
        </li>
      )}
    </ul>
  );
}
