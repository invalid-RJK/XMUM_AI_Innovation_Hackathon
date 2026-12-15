import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Check, Download, Pencil, Plus, RotateCcw, Send, Sparkles, TriangleAlert, Upload, X } from "lucide-react";
import type { AssessmentPlan, CourseAssessment, CourseAssessmentKind, CourseAssessments } from "../types/domain";
import { api } from "../api/apiClient";
import { useApiResource } from "../hooks/useApiResource";
import { useElapsedSeconds } from "../hooks/useElapsedSeconds";
import { useUnsavedWarning } from "../hooks/useUnsavedWarning";
import { canManageInquiries, ROLE_LABELS, useSession } from "../state/sessionStore";
import { fmtDateTime } from "../utils/dateFormat";
import AssessmentCard from "../components/assessments/AssessmentCard";
import { ASSESSMENT_KINDS, PLAN_STATUS } from "../components/assessments/assessmentLabels";

const ACTION_LABELS = { submit: "Sent for approval", approve: "Approved", request_changes: "Changes requested" };
const SOURCE_LABELS = { upload: "the uploaded proposed syllabus", proposal: "the approved proposed syllabus", course: "the course's syllabus on file" };

/** One course's assessments: review and edit them, then send them to the head of department. */
export default function CourseAssessmentDetailPage() {
  const { code = "" } = useParams();
  const admin = canManageInquiries(useSession()?.user.role);
  const { data, error: loadError, setData } = useApiResource<CourseAssessments>(`/api/course-assessments/${code}`);
  const [draft, setDraft] = useState<CourseAssessment[] | null>(null);
  const [openId, setOpenId] = useState<string | null>(null);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState("");
  const waited = useElapsedSeconds(busy !== "");
  useUnsavedWarning(draft !== null);
  const [error, setError] = useState("");

  if (loadError) return <p className="card mx-auto max-w-5xl border-rose-200 bg-rose-50 px-5 py-3 text-sm text-rose-700">{loadError}</p>;
  if (!data) return <p className="card mx-auto max-w-5xl p-10 text-center text-slate-500">Loading assessments...</p>;
  const { course, plan } = data;

  const run = async (label: string, fn: () => Promise<AssessmentPlan>) => {
    setBusy(label);
    setError("");
    try {
      const updated = await fn();
      setData({ course, plan: updated });
      return updated;
    } catch (e) {
      setError((e as Error).message);
      return null;
    } finally {
      setBusy("");
    }
  };
  const create = () => {
    if (plan && !confirm("Draft all assessments again? This starts a new version of them.")) return;
    void run("draft", () => api.post(`/api/course-assessments/${code}`));
  };

  const header = (
    <>
      <Link to="/assessments" className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 hover:text-slate-900">
        <ArrowLeft className="size-4" /> All courses
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">
            {course.code} · {course.name}
          </h1>
          <p className="mt-1 text-slate-600">
            {plan ? `Version ${plan.version}, drafted from ${SOURCE_LABELS[plan.source]}${plan.sourceFilename ? ` (${plan.sourceFilename})` : ""}.` : "No assessments yet."}
          </p>
        </div>
        {plan && <span className={`rounded-full px-3 py-1 text-xs font-semibold ${PLAN_STATUS[plan.status].style}`}>{PLAN_STATUS[plan.status].label}</span>}
      </div>
    </>
  );
  const errorBox = error && <p role="alert" className="card sticky bottom-4 border-rose-200 bg-rose-50 px-5 py-3 text-sm text-rose-700">{error}</p>;

  if (!plan) {
    return (
      <div className="mx-auto max-w-5xl space-y-6">
        {header}
        <section className="card p-10 text-center">
          <p className="text-slate-600">
            {admin ? "Upload the proposed syllabus of this course, or start from what the portal already has." : "The assessments of this course are not available yet."}
          </p>
          {admin && (
            <div className="mt-6 flex flex-wrap justify-center gap-3">
              <Link to="/assessments/upload" className="btn-primary">
                <Upload className="size-4" /> Upload proposed syllabus
              </Link>
              <button onClick={create} disabled={!!busy} className="btn-ghost">
                <Sparkles className="size-4" /> {busy ? `Drafting, usually about a minute... ${waited} s` : "Draft from the portal's syllabus"}
              </button>
            </div>
          )}
        </section>
        {errorBox}
      </div>
    );
  }

  const editing = draft !== null;
  const items = draft ?? plan.items;
  const url = `/api/course-assessments/plans/${plan.id}`;
  const save = async () => {
    if (await run("save", () => api.put(url, { items: draft, updatedAt: plan.updatedAt }))) setDraft(null);
  };
  const act = async (action: keyof typeof ACTION_LABELS) => {
    if (action === "request_changes" && !comment.trim()) return setError("Add a comment that says what should change.");
    if (await run(action, () => api.post(`${url}/actions`, { action, comment, updatedAt: plan.updatedAt }))) setComment("");
  };
  const download = async (answers: boolean) => {
    setError("");
    try {
      await api.download(`${url}/export?answers=${answers}`);
    } catch (e) {
      setError((e as Error).message);
    }
  };
  const addItem = async (kind: CourseAssessmentKind) => {
    const updated = await run("add", () => api.post(`${url}/items`, { kind }));
    if (updated) setOpenId(updated.items[updated.items.length - 1].id);
  };
  const templates = items.filter((i) => i.method === "template").length;
  const lastRequest = plan.status === "CHANGES_REQUESTED" ? [...plan.reviews].reverse().find((r) => r.action === "request_changes") : undefined;

  return (
    <div className="mx-auto max-w-5xl space-y-6 pb-12">
      {header}

      {lastRequest && (
        <div className="card border-orange-200 bg-orange-50 px-5 py-4 text-sm text-orange-800">
          <p className="font-semibold">The head of department asked for changes</p>
          <p className="mt-1 whitespace-pre-line">{lastRequest.comment}</p>
        </div>
      )}
      {plan.status !== "APPROVED" && templates > 0 && (
        <div className="card border-amber-200 bg-amber-50 px-5 py-4 text-sm text-amber-800">
          <p className="flex items-center gap-2 font-semibold">
            <TriangleAlert className="size-4 shrink-0" /> {templates} assessment{templates === 1 ? " uses" : "s use"} general template questions
          </p>
          <p className="mt-1">
            {plan.canEdit
              ? `Replace them with questions specific to this course${plan.agentAvailable ? ", or redraft them with the AI agent" : ". The AI agent is off here"}.`
              : "They were not adapted to this course. Open each assessment to check them before you decide."}
          </p>
        </div>
      )}

      {plan.canEdit && (
        <div className="flex flex-wrap items-center gap-2">
          {editing ? (
            <>
              <button onClick={save} disabled={!!busy} className="btn-primary">
                <Check className="size-4" /> {busy === "save" ? "Saving..." : "Save changes"}
              </button>
              <button onClick={() => setDraft(null)} disabled={!!busy} className="btn-ghost">
                <X className="size-4" /> Discard
              </button>
            </>
          ) : (
            <>
              <button onClick={() => setDraft(structuredClone(plan.items))} disabled={!!busy} className="btn-ghost">
                <Pencil className="size-4" /> Edit
              </button>
              <button onClick={create} disabled={!!busy} className="btn-ghost">
                <Sparkles className="size-4" /> {busy === "draft" ? `Drafting, usually about a minute... ${waited} s` : "Draft all again"}
              </button>
            </>
          )}
        </div>
      )}
      {admin && plan.status === "APPROVED" && (
        <Link to="/assessments/upload" className="btn-ghost">
          <Upload className="size-4" /> Start a new version
        </Link>
      )}

      {!editing && (
        <div className="flex flex-wrap items-center gap-2">
          <button onClick={() => download(false)} className="btn-ghost">
            <Download className="size-4" /> Papers for students (DOCX)
          </button>
          <button onClick={() => download(true)} className="btn-ghost">
            <Download className="size-4" /> Marking guide with answers (DOCX)
          </button>
          {plan.status !== "APPROVED" && <span className="text-xs text-slate-500">Marked DRAFT until approved.</span>}
        </div>
      )}

      {ASSESSMENT_KINDS.map((k) => {
        const group = items.filter((i) => i.kind === k.kind);
        if (!group.length && !plan.canEdit) return null;
        return (
          <section key={k.kind} className="space-y-3">
            <div className="flex items-center justify-between gap-3">
              <h2 className="text-lg font-semibold">
                {k.many} {group.length > 0 && <span className="text-sm font-normal text-slate-500">{Math.round(group.reduce((n, i) => n + i.weight, 0) * 100) / 100}% of the grade</span>}
              </h2>
              {plan.canEdit && !editing && (
                <button onClick={() => addItem(k.kind)} disabled={!!busy} className="chip inline-flex items-center gap-1">
                  <Plus className="size-3.5" /> Add
                </button>
              )}
            </div>
            {!group.length && <p className="text-sm text-slate-500">Not in this syllabus.</p>}
            {group.map((i) => (
              <AssessmentCard
                key={i.id}
                item={i}
                weeks={plan.weeks.length}
                open={openId === i.id}
                onToggle={() => setOpenId(openId === i.id ? null : i.id)}
                editing={editing}
                busy={!!busy}
                onChange={(patch) => setDraft(items.map((x) => (x.id === i.id ? { ...x, ...patch } : x)))}
                onRemove={() => setDraft(items.filter((x) => x.id !== i.id))}
                onRedraft={
                  plan.canEdit && plan.agentAvailable
                    ? () => {
                        if (confirm(`Replace the questions, answers and criteria of "${i.name}"?`)) void run("redraft", () => api.post(`${url}/items/${i.id}/redraft`));
                      }
                    : undefined
                }
              />
            ))}
          </section>
        );
      })}

      {busy === "redraft" && <p className="text-sm text-slate-500">The AI agent is redrafting the assessment... {waited} s</p>}

      {plan.reviews.length > 0 && (
        <section className="card p-6">
          <h2 className="text-lg font-semibold">History</h2>
          <ul className="mt-3 space-y-2 text-sm">
            {[...plan.reviews].reverse().map((r, n) => (
              <li key={n}>
                <b>{ACTION_LABELS[r.action]}</b> by {r.actorEmail} ({ROLE_LABELS[r.actorRole]}) <span className="text-slate-400">{fmtDateTime(r.createdAt)}</span>
                {r.comment && <p className="whitespace-pre-line text-slate-600">{r.comment}</p>}
              </li>
            ))}
          </ul>
        </section>
      )}

      {plan.allowedActions.length > 0 && !editing && (
        <section className="card p-6">
          <h2 className="text-lg font-semibold">{plan.allowedActions.includes("submit") ? "Send to the head of department" : "Your decision"}</h2>
          {plan.allowedActions.includes("submit") && plan.problems.length > 0 ? (
            <div className="mt-3 text-sm text-amber-800">
              <p className="font-semibold">Fix these first:</p>
              <ul className="mt-1 list-disc pl-5">
                {plan.problems.map((p) => (
                  <li key={p}>{p}</li>
                ))}
              </ul>
            </div>
          ) : (
            <label className="mt-3 block text-sm font-medium">
              Comment <span className="font-normal text-slate-500">{plan.allowedActions.includes("submit") ? "(optional)" : "(required to request changes)"}</span>
              <textarea rows={3} maxLength={4000} value={comment} onChange={(e) => setComment(e.target.value)} className="field mt-2 font-normal" />
            </label>
          )}
          <div className="mt-4 flex flex-wrap justify-end gap-2">
            {plan.allowedActions.includes("submit") && (
              <button onClick={() => act("submit")} disabled={!!busy || plan.problems.length > 0} className="btn-primary">
                <Send className="size-4" /> {busy === "submit" ? "Sending..." : "Send for approval"}
              </button>
            )}
            {plan.allowedActions.includes("request_changes") && (
              <button onClick={() => act("request_changes")} disabled={!!busy} className="btn-ghost">
                <RotateCcw className="size-4" /> Request changes
              </button>
            )}
            {plan.allowedActions.includes("approve") && (
              <button onClick={() => act("approve")} disabled={!!busy} className="btn-primary">
                <Check className="size-4" /> Approve
              </button>
            )}
          </div>
        </section>
      )}
      {errorBox}
    </div>
  );
}
