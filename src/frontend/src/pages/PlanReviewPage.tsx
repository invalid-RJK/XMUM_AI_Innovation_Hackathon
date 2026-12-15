import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Check, CircleX, FileCheck2, RotateCcw, Send, TriangleAlert, Users } from "lucide-react";
import type { PendingReview, ScheduleProposal, StaffUser, WorkflowAction } from "../types/domain";
import { api } from "../api/apiClient";
import { useApiResource } from "../hooks/useApiResource";
import { ROLE_LABELS } from "../state/sessionStore";
import { fmtDateTime } from "../utils/dateFormat";
import FeedbackSummaryPanel from "../components/proposals/FeedbackSummaryPanel";
import WorkloadChart from "../components/proposals/WorkloadChart";
import SyllabusDocumentEditor from "../components/proposals/SyllabusDocumentEditor";

/** The lecturer's page for a proposed course plan: participants on top, the plan, then decide and send. */
export default function PlanReviewPage() {
  const { inquiryId } = useParams();
  const navigate = useNavigate();
  const { data: pending, error } = useApiResource<PendingReview[]>("/api/proposals/pending-review");
  const current = inquiryId ?? pending?.[0]?.inquiryId;

  if (error) return <p className="card mx-auto max-w-6xl border-rose-200 bg-rose-50 px-5 py-3 text-sm text-rose-700">{error}</p>;
  if (!pending) return <p className="card mx-auto max-w-xl p-10 text-center text-slate-500">Loading plans...</p>;
  if (!current) {
    return (
      <div className="card mx-auto flex max-w-xl flex-col items-center p-10 text-center">
        <FileCheck2 className="size-8 text-slate-400" />
        <h1 className="mt-3 text-xl font-semibold">No plan is waiting for your review</h1>
        <p className="mt-1 text-slate-500">A proposed course plan appears here once an admin submits it.</p>
        <Link to="/shared-plans" className="btn-ghost mt-6">
          See shared plans
        </Link>
      </div>
    );
  }
  return (
    <div className="mx-auto max-w-6xl space-y-6">
      {pending.length > 1 && (
        <label className="flex items-center gap-3 text-sm font-medium">
          Plan to review
          <select value={current} onChange={(e) => navigate(`/reviews/${e.target.value}`)} className="field !w-auto">
            {pending.map((p) => (
              <option key={p.inquiryId} value={p.inquiryId}>
                {p.courseCode} · {p.courseName} ({p.intake})
              </option>
            ))}
          </select>
        </label>
      )}
      <PlanReview key={current} inquiryId={current} />
    </div>
  );
}

type Decision = Exclude<WorkflowAction, "submit">;

const DECISIONS: { action: Decision; label: string; text: string; icon: React.ReactNode }[] = [
  { action: "approve", label: "Approve", text: "Goes to the head of department next.", icon: <Check className="size-4" /> },
  { action: "request_revision", label: "Request revision", text: "Goes back to the admin with your comment.", icon: <RotateCcw className="size-4" /> },
  { action: "reject", label: "Reject", text: "The original syllabus stays in force.", icon: <CircleX className="size-4" /> },
];

function PlanReview({ inquiryId }: { inquiryId: string }) {
  const navigate = useNavigate();
  const { data: proposal, error: loadError } = useApiResource<ScheduleProposal>(`/api/proposals/by-inquiry/${inquiryId}`);
  const { data: people, error: peopleError } = useApiResource<StaffUser[]>(proposal ? `/api/proposals/${proposal.id}/participants` : null);
  /** null until the lecturer changes it: the head of department and admins, who act on the plan next. */
  const [picked, setPicked] = useState<string[] | null>(null);
  const [view, setView] = useState<"proposed" | "original">("proposed");
  const [expandedWeek, setExpandedWeek] = useState<string | null>(null);
  const [decision, setDecision] = useState<Decision | null>(null);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  if (loadError) {
    return (
      <div className="card mx-auto max-w-xl p-10 text-center">
        <p className="text-slate-600">This plan is not waiting for your review.</p>
        <Link to="/" className="btn-primary mt-6">
          Back to my surveys
        </Link>
      </div>
    );
  }
  if (!proposal) return <p className="card p-10 text-center text-slate-500">Loading plan...</p>;

  const doc = proposal.document;
  const recipients = picked ?? (people ?? []).filter((p) => p.role === "dept_head" || p.role === "admin").map((p) => p.email);
  const toggle = (email: string) =>
    setPicked(recipients.includes(email) ? recipients.filter((e) => e !== email) : [...recipients, email]);
  const commentRequired = decision === "request_revision" || decision === "reject";
  const earlier = proposal.reviews.filter((r) => r.comment);

  const send = async () => {
    if (!recipients.length) return setError("Choose at least one participant at the top of the page.");
    if (!decision) return setError("Choose your decision first.");
    if (commentRequired && !comment.trim()) return setError("Add a comment explaining your decision.");
    setBusy(true);
    setError("");
    try {
      const sent = await api.post<{ id: string }>(`/api/proposals/${proposal.id}/send-review`, { recipients, action: decision, comment: comment.trim() });
      navigate(`/shared-plans/${sent.id}`, { replace: true });
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };

  return (
    <>
      <section className="card p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-lg font-semibold">
              <Users className="size-5 text-slate-400" /> Participants
            </h2>
            <p className="mt-1 text-sm text-slate-500">Choose who receives the modified plan with your review. They see it under Shared Plans.</p>
          </div>
          {people && (
            <button
              onClick={() => setPicked(recipients.length === people.length ? [] : people.map((p) => p.email))}
              className="chip"
            >
              {recipients.length === people.length ? "Clear all" : "Select all"}
            </button>
          )}
        </div>
        {peopleError && <p className="mt-3 text-sm text-rose-600">{peopleError}</p>}
        <div className="mt-4 grid max-h-72 gap-2 overflow-y-auto sm:grid-cols-2 lg:grid-cols-3">
          {people?.map((p) => (
            <label
              key={p.email}
              className={`flex cursor-pointer items-center gap-3 rounded-xl border px-4 py-3 ${recipients.includes(p.email) ? "border-navy-900 bg-navy-900/5" : "border-slate-200 hover:bg-slate-50"}`}
            >
              <input type="checkbox" checked={recipients.includes(p.email)} onChange={() => toggle(p.email)} className="size-4 shrink-0 accent-navy-900" />
              <span className="min-w-0">
                <span className="block truncate text-sm font-semibold">{p.name}</span>
                <span className="block truncate text-xs text-slate-500">
                  {ROLE_LABELS[p.role]} · {p.email}
                </span>
              </span>
            </label>
          ))}
        </div>
      </section>

      <div>
        <h1 className="text-2xl font-bold">
          Review {doc.courseCode} · {doc.courseName}
        </h1>
        <p className="mt-1 max-w-3xl text-slate-600">{proposal.summary}</p>
      </div>

      {earlier.length > 0 && (
        <section className="card p-6">
          <h2 className="text-lg font-semibold">Earlier comments</h2>
          <ul className="mt-3 space-y-2 text-sm">
            {earlier.map((r, i) => (
              <li key={i}>
                <b>{ROLE_LABELS[r.actorRole]}</b> <span className="text-slate-400">{fmtDateTime(r.createdAt)}</span>
                <p className="text-slate-600">{r.comment}</p>
              </li>
            ))}
          </ul>
        </section>
      )}

      <FeedbackSummaryPanel analysis={proposal.analysis} baselineText="as heavy" />
      <WorkloadChart
        weeks={doc.weeks}
        onPickWeek={(id) => {
          setExpandedWeek(id);
          document.getElementById(`week-${id}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
        }}
      />
      {proposal.warnings.length > 0 && (
        <div className="card border-amber-200 bg-amber-50 px-5 py-4 text-sm text-amber-800">
          <p className="flex items-center gap-2 font-semibold">
            <TriangleAlert className="size-4" /> Constraint check
          </p>
          <ul className="mt-1 list-disc pl-6">
            {proposal.warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </div>
      )}
      <SyllabusDocumentEditor
        document={doc}
        editing={false}
        view={view}
        onViewChange={setView}
        expandedWeek={expandedWeek}
        onExpand={setExpandedWeek}
        onChange={() => undefined}
      />

      <section className="card p-6">
        <h2 className="text-lg font-semibold">Your review</h2>
        <div className="mt-4 grid gap-2 sm:grid-cols-3" role="radiogroup" aria-label="Decision">
          {DECISIONS.map((d) => (
            <button
              key={d.action}
              role="radio"
              aria-checked={decision === d.action}
              onClick={() => {
                setDecision(d.action);
                setError("");
              }}
              className={`rounded-xl border px-4 py-3 text-left ${decision === d.action ? "border-navy-900 bg-navy-900 text-white" : "border-slate-200 hover:bg-slate-50"}`}
            >
              <span className="flex items-center gap-2 text-sm font-semibold">
                {d.icon} {d.label}
              </span>
              <span className={`mt-1 block text-xs ${decision === d.action ? "text-white/70" : "text-slate-500"}`}>{d.text}</span>
            </button>
          ))}
        </div>
        <label className="mt-4 block text-sm font-medium">
          Comment <span className="font-normal text-slate-500">{commentRequired ? "(required)" : "(optional)"}</span>
          <textarea value={comment} onChange={(e) => setComment(e.target.value)} rows={4} maxLength={4000} className="field mt-2 font-normal" placeholder="What works, and what should change?" />
        </label>
      </section>

      {error && <p className="card border-rose-200 bg-rose-50 px-5 py-3 text-sm text-rose-700">{error}</p>}
      <div className="flex flex-wrap items-center justify-end gap-4 pb-12">
        <span className="text-sm text-slate-500">
          To {recipients.length} participant{recipients.length === 1 ? "" : "s"}
        </span>
        <button onClick={send} disabled={busy} className="btn-primary">
          <Send className="size-4" /> {busy ? "Sending..." : "Send"}
        </button>
      </div>
    </>
  );
}
