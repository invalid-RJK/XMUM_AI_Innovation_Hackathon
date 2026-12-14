import { Plus, Trash2 } from "lucide-react";
import type { CourseDraft, PlanWeek } from "../../types/domain";

interface Props {
  draft: CourseDraft;
  onChange: (draft: CourseDraft) => void;
}

/** Review/edit the structure extracted from an uploaded syllabus before saving it. */
export default function CourseDraftForm({ draft, onChange }: Props) {
  const set = <K extends keyof CourseDraft>(key: K, value: CourseDraft[K]) => onChange({ ...draft, [key]: value });
  const setWeek = (i: number, patch: Partial<PlanWeek>) => set("plan", draft.plan.map((w, j) => (j === i ? { ...w, ...patch } : w)));
  const renumber = (plan: PlanWeek[]) => plan.map((w, i) => ({ ...w, week: i + 1 }));

  return (
    <div className="space-y-6">
      <section className="card grid gap-4 p-6 md:grid-cols-4">
        <Field label="Course code" hint="e.g. CSC201">
          <input value={draft.code} onChange={(e) => set("code", e.target.value.toUpperCase().replace(/\s/g, ""))} className="field" />
        </Field>
        <Field label="Course name" wide>
          <input value={draft.name} onChange={(e) => set("name", e.target.value)} className="field" />
        </Field>
        <Field label="Credits">
          <input type="number" min={1} value={draft.credits} onChange={(e) => set("credits", Number(e.target.value))} className="field" />
        </Field>
        <Field label="Classes per week" hint="Class meetings">
          <input type="number" min={1} max={7} value={draft.classesPerWeek} onChange={(e) => set("classesPerWeek", Number(e.target.value))} className="field" />
        </Field>
        <Field label="Class duration" hint="Minutes per class">
          <input type="number" min={15} max={480} step={15} value={draft.classMinutes} onChange={(e) => set("classMinutes", Number(e.target.value))} className="field" />
        </Field>
        <Field label="Location" wide>
          <input value={draft.location} onChange={(e) => set("location", e.target.value)} className="field" />
        </Field>
        <Field label="Enrolled students" hint="Invited to student surveys">
          <input type="number" min={1} value={draft.enrolledStudents} onChange={(e) => set("enrolledStudents", Number(e.target.value))} className="field" />
        </Field>
        <Field label="Teaching staff" hint="Invited to lecturer surveys">
          <input type="number" min={1} value={draft.teachingStaff} onChange={(e) => set("teachingStaff", Number(e.target.value))} className="field" />
        </Field>
        <Field label="Purpose of the course" full>
          <textarea rows={3} value={draft.purpose} onChange={(e) => set("purpose", e.target.value)} className="field" />
        </Field>
        <Field label="Specific objectives (one per line)" wide>
          <textarea rows={4} value={draft.objectives.join("\n")} onChange={(e) => set("objectives", e.target.value.split("\n"))} className="field" />
        </Field>
        <Field label="Texts (one per line)" wide>
          <textarea rows={4} value={draft.texts.join("\n")} onChange={(e) => set("texts", e.target.value.split("\n"))} className="field" />
        </Field>
        <Field label="Holiday weeks" hint="Comma-separated; nothing is moved into these" wide>
          <input
            value={draft.holidayWeeks.join(", ")}
            onChange={(e) => set("holidayWeeks", e.target.value.split(",").map((x) => Number(x.trim())).filter((n) => Number.isInteger(n) && n > 0))}
            className="field"
          />
        </Field>
      </section>

      <section className="card overflow-hidden">
        <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
          <div>
            <h2 className="text-lg font-semibold">Weekly plan</h2>
            <p className="text-sm text-slate-500">Hours are estimated workload per week; adjust them to match reality.</p>
          </div>
          <button
            onClick={() => set("plan", renumber([...draft.plan, { week: 0, topic: "", homework: "", due: "", hours: 4 }]))}
            className="btn-ghost !py-2"
          >
            <Plus className="size-4" /> Add week
          </button>
        </div>
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left">
            <tr>
              <th className="w-16 px-4 py-3 font-medium">Week</th>
              <th className="px-4 py-3 font-medium">Topic</th>
              <th className="px-4 py-3 font-medium">Homework</th>
              <th className="px-4 py-3 font-medium">Assessments (separate with +)</th>
              <th className="w-24 px-4 py-3 font-medium">Hours</th>
              <th className="w-12" />
            </tr>
          </thead>
          <tbody>
            {draft.plan.map((w, i) => (
              <tr key={i} className="border-t border-slate-100">
                <td className="px-4 py-2 font-semibold text-slate-500">{w.week}</td>
                <td className="px-2 py-2"><input value={w.topic} onChange={(e) => setWeek(i, { topic: e.target.value })} className="field !py-1.5" /></td>
                <td className="px-2 py-2"><input value={w.homework} onChange={(e) => setWeek(i, { homework: e.target.value })} className="field !py-1.5" /></td>
                <td className="px-2 py-2"><input value={w.due} onChange={(e) => setWeek(i, { due: e.target.value })} className="field !py-1.5" /></td>
                <td className="px-2 py-2"><input type="number" min={0} value={w.hours} onChange={(e) => setWeek(i, { hours: Number(e.target.value) })} className="field !py-1.5" /></td>
                <td className="px-2 py-2">
                  <button onClick={() => set("plan", renumber(draft.plan.filter((_, j) => j !== i)))} className="text-slate-400 hover:text-rose-600" aria-label="Remove week">
                    <Trash2 className="size-4" />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}

function Field({ label, hint, wide, full, children }: { label: string; hint?: string; wide?: boolean; full?: boolean; children: React.ReactNode }) {
  return (
    <label className={`block ${full ? "md:col-span-4" : wide ? "md:col-span-2" : ""}`}>
      <span className="text-sm font-medium">{label}</span>
      {hint && <span className="ml-2 text-xs text-slate-400">{hint}</span>}
      <div className="mt-1.5">{children}</div>
    </label>
  );
}
