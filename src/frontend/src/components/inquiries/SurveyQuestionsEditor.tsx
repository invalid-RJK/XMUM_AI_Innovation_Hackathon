import { useEffect, useState } from "react";
import { CheckCircle2, Plus, RefreshCw, Save, Sparkles, Trash2 } from "lucide-react";
import type { Group, Inquiry, SurveyQuestion } from "../../types/domain";
import { api } from "../../api/apiClient";
import { fmtDateTime } from "../../utils/dateFormat";

/** Questions the workload trigger reads: wording may change, but they can't be removed. */
const CORE_KEYS = ["week_load", "overall_load", "comment"];
const SOURCE_LABELS: Record<string, string> = {
  llm: "Drafted by the AI agent",
  "rule-based": "Standard question set",
  mixed: "Partly drafted by the AI agent",
  edited: "Edited by an admin",
};
const KIND_LABELS: Record<string, string> = { week_grid: "Rating per week (1-5)", likert: "5-point scale", number: "Number", text: "Free text" };

interface Props {
  inquiry: Inquiry;
  editable: boolean;
  onChanged: (updated: Inquiry) => void;
}

/**
 * Step 2 (survey designer): review the drafted questions for each surveyed group, edit them,
 * redraft them, and approve them. An inquiry can only be launched once its questions are approved.
 */
export default function SurveyQuestionsEditor({ inquiry, editable, onChanged }: Props) {
  const groups = (["student", "lecturer"] as Group[]).filter((g) => inquiry.audiences.includes(g));
  const [group, setGroup] = useState<Group>(groups[0] ?? "student");
  const [sets, setSets] = useState<Record<Group, SurveyQuestion[]> | null>(null);
  const [draft, setDraft] = useState<SurveyQuestion[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const approved = !!inquiry.questions.approvedAt;

  useEffect(() => {
    let live = true;
    api.get<Record<Group, SurveyQuestion[]>>(`/api/inquiries/${inquiry.id}/questions`).then((s) => live && setSets(s)).catch((e) => setError(e.message));
    return () => {
      live = false;
    };
  }, [inquiry.id, inquiry.questions.source, inquiry.questions.approvedAt]);

  const questions = draft ?? sets?.[group] ?? [];
  const dirty = draft !== null;

  const run = async (fn: () => Promise<Inquiry>) => {
    setBusy(true);
    setError("");
    try {
      onChanged(await fn());
      setDraft(null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const update = (i: number, patch: Partial<SurveyQuestion>) => setDraft(questions.map((q, j) => (j === i ? { ...q, ...patch } : q)));
  const remove = (i: number) => setDraft(questions.filter((_, j) => j !== i));
  const add = () => {
    const at = Math.max(0, questions.length - 1); // before the closing comment question
    const key = `extra_${Date.now().toString(36).slice(-4)}`;
    const q: SurveyQuestion = { key, kind: "likert", prompt: "", required: true, options: {} };
    setDraft([...questions.slice(0, at), q, ...questions.slice(at)]);
  };

  return (
    <section className="card p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">Survey questions</h2>
          <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-slate-500">
            {inquiry.questions.source === "llm" || inquiry.questions.source === "mixed" ? <Sparkles className="size-4 text-amber-500" /> : null}
            {SOURCE_LABELS[inquiry.questions.source ?? ""] ?? "Question set"}
            {approved ? (
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-700">
                <CheckCircle2 className="size-3.5" /> Approved {inquiry.questions.approvedAt ? fmtDateTime(inquiry.questions.approvedAt) : ""}
              </span>
            ) : (
              <span className="rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-semibold text-amber-700">Needs approval before launch</span>
            )}
          </p>
        </div>
        {groups.length > 1 && (
          <div className="flex rounded-xl border border-slate-200 p-1 text-sm">
            {groups.map((g) => (
              <button
                key={g}
                disabled={dirty}
                onClick={() => setGroup(g)}
                className={`rounded-lg px-3 py-1.5 font-semibold ${group === g ? "bg-navy-900 text-white" : "text-slate-600"} disabled:opacity-60`}
              >
                {g === "student" ? "Students" : "Lecturers"}
              </button>
            ))}
          </div>
        )}
      </div>

      {!sets ? (
        <p className="mt-4 text-sm text-slate-500">Loading questions...</p>
      ) : (
        <ol className="mt-4 space-y-3">
          {questions.map((q, i) => {
            const core = CORE_KEYS.includes(q.key);
            return (
              <li key={q.key} className="rounded-xl border border-slate-200 p-4">
                <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
                  <span className="font-semibold text-slate-700">Q{i + 1}</span>
                  {editable && !core ? (
                    <select value={q.kind} onChange={(e) => update(i, { kind: e.target.value as SurveyQuestion["kind"], options: e.target.value === "number" ? { min: 0, max: 40 } : {} })} className="field !w-auto !py-1 text-xs">
                      <option value="likert">5-point scale</option>
                      <option value="number">Number</option>
                      <option value="text">Free text</option>
                    </select>
                  ) : (
                    <span className="rounded-full bg-slate-100 px-2 py-0.5">{KIND_LABELS[q.kind]}</span>
                  )}
                  {core && <span className="rounded-full bg-navy-900/5 px-2 py-0.5 text-navy-900">Used by the workload trigger</span>}
                  {editable && q.kind === "number" && !core && (
                    <span className="flex items-center gap-1">
                      min <input type="number" value={q.options.min ?? 0} onChange={(e) => update(i, { options: { ...q.options, min: Number(e.target.value) } })} className="field !w-16 !py-1 text-xs" />
                      max <input type="number" value={q.options.max ?? 40} onChange={(e) => update(i, { options: { ...q.options, max: Number(e.target.value) } })} className="field !w-16 !py-1 text-xs" />
                    </span>
                  )}
                  {editable && !core && (
                    <button onClick={() => remove(i)} className="ml-auto text-rose-600 hover:underline" title="Remove question">
                      <Trash2 className="size-4" />
                    </button>
                  )}
                </div>
                {editable ? (
                  <textarea value={q.prompt} onChange={(e) => update(i, { prompt: e.target.value })} rows={2} maxLength={300} className="field mt-2 text-sm" placeholder="Question wording" />
                ) : (
                  <p className="mt-2 text-sm">{q.prompt}</p>
                )}
              </li>
            );
          })}
        </ol>
      )}

      {error && <p className="mt-3 text-sm text-rose-600">{error}</p>}

      {editable && (
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <button onClick={add} disabled={busy || questions.length >= 15} className="btn-ghost">
            <Plus className="size-4" /> Add question
          </button>
          {dirty ? (
            <>
              <button onClick={() => run(() => api.put<Inquiry>(`/api/inquiries/${inquiry.id}/questions`, { group, questions }))} disabled={busy} className="btn-primary">
                <Save className="size-4" /> Save changes
              </button>
              <button onClick={() => setDraft(null)} disabled={busy} className="btn-ghost">
                Discard
              </button>
            </>
          ) : (
            <>
              <button
                onClick={() => confirm("Draft all questions again? Your edits will be replaced.") && run(() => api.post<Inquiry>(`/api/inquiries/${inquiry.id}/questions/regenerate`))}
                disabled={busy}
                className="btn-ghost"
                title="Draft again (with the AI agent when it is configured)"
              >
                <RefreshCw className="size-4" /> Redraft
              </button>
              {!approved && (
                <button onClick={() => run(() => api.post<Inquiry>(`/api/inquiries/${inquiry.id}/questions/approve`))} disabled={busy} className="btn-primary ml-auto">
                  <CheckCircle2 className="size-4" /> Approve questions
                </button>
              )}
            </>
          )}
        </div>
      )}
    </section>
  );
}
