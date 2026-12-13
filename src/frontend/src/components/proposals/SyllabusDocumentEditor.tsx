import { ChevronDown, Plus, Trash2 } from "lucide-react";
import type { SyllabusDocument, SyllabusWeek } from "../../types/domain";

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

/**
 * The syllabus itself: structure from syllabus-document-template.png, visuals
 * from the dashboard design system. Read-only or inline-editable.
 */
export default function SyllabusDocumentEditor({ document: s, editing, view, onViewChange, expandedWeek, onExpand, onChange }: Props) {
  const changedCount = s.weeks.filter((w) => w.changed).length;
  const patchWeek = (id: string, p: Partial<SyllabusWeek>) => onChange({ weeks: s.weeks.map((w) => (w.id === id ? { ...w, ...p } : w)) });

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
            const due = view === "original" ? w.originalDue : w.due;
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
                      <Editable editing={editing} value={w.topic} onChange={(v) => patchWeek(w.id, { topic: v })} className="font-semibold" />
                      <FieldLine label="Homework" editing={editing} value={w.homework} onChange={(v) => patchWeek(w.id, { homework: v })} />
                      <FieldLine label="Due" editing={editing} value={due} onChange={(v) => patchWeek(w.id, { due: v })} />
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
                      {w.originalDue !== w.due && (
                        <p className="mt-1">
                          Due originally: <i>{w.originalDue || "nothing"}</i>. Due in the proposal: <i>{w.due || "nothing"}</i>.
                        </p>
                      )}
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
              {editing ? (
                <Editable editing value={s.finalExam} onChange={(v) => onChange({ finalExam: v })} className="mt-2 text-center text-sm text-slate-900" />
              ) : (
                <DateParts date={s.finalExam} light />
              )}
            </div>
            <div className="flex items-center px-5 font-semibold">Final Exam</div>
          </div>
        </div>
      </div>
    </section>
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

function FieldLine({ label, value, editing, onChange }: { label: string; value: string; editing: boolean; onChange: (v: string) => void }) {
  if (!editing)
    return value ? (
      <p className="text-sm">
        <span className="text-slate-400">{label}</span> <span className="text-slate-700">{value}</span>
      </p>
    ) : null;
  return (
    <div className="flex items-center gap-2">
      <span className="w-20 shrink-0 text-sm text-slate-400">{label}</span>
      <Editable editing value={value} onChange={onChange} className="text-sm" />
    </div>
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
