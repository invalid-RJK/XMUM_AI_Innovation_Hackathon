import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, ChevronRight, Inbox, Send } from "lucide-react";
import type { SharedPlan, SharedPlanDetail, WorkflowAction } from "../types/domain";
import { useApiResource } from "../hooks/useApiResource";
import { fmtDateTime } from "../utils/dateFormat";
import SyllabusDocumentEditor from "../components/proposals/SyllabusDocumentEditor";

const DECISION_LABELS: Record<WorkflowAction, string> = {
  submit: "Submitted",
  approve: "Approved by the lecturer",
  request_revision: "Revision requested",
  reject: "Rejected by the lecturer",
};
const DECISION_STYLES: Record<WorkflowAction, string> = {
  submit: "bg-slate-100 text-slate-600",
  approve: "bg-emerald-50 text-emerald-700",
  request_revision: "bg-orange-50 text-orange-600",
  reject: "bg-rose-50 text-rose-700",
};

/** Reviewed course plans a lecturer sent to colleagues: the list, or one plan as it was when sent. */
export default function SharedPlansPage() {
  const { planId } = useParams();
  return planId ? <SharedPlanView key={planId} planId={planId} /> : <SharedPlanList />;
}

function Decision({ action }: { action: WorkflowAction }) {
  return <span className={`shrink-0 rounded-full px-3 py-1 text-xs font-semibold ${DECISION_STYLES[action]}`}>{DECISION_LABELS[action]}</span>;
}

const names = (p: SharedPlan) => p.recipients.map((r) => r.name).join(", ");

function SharedPlanList() {
  const { data: plans, error } = useApiResource<SharedPlan[]>("/api/shared-plans", 30000);
  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Shared plans</h1>
        <p className="mt-1 text-slate-600">Course plans reviewed by a lecturer and sent to you, or sent by you.</p>
      </div>
      {error && <p className="card border-rose-200 bg-rose-50 px-5 py-3 text-sm text-rose-700">{error}</p>}
      {!plans && !error && <p className="card p-10 text-center text-slate-500">Loading plans...</p>}
      {plans?.length === 0 && <p className="card p-10 text-center text-slate-500">No plans have been shared with you yet.</p>}
      <ul className="space-y-3">
        {plans?.map((p) => (
          <li key={p.id}>
            <Link to={`/shared-plans/${p.id}`} className="card flex items-center gap-4 px-5 py-4 transition hover:border-navy-700/30 hover:shadow-md">
              {p.sentByMe ? <Send className="size-5 shrink-0 text-slate-400" /> : <Inbox className="size-5 shrink-0 text-slate-400" />}
              <div className="min-w-0 flex-1">
                <p className="truncate font-semibold">
                  {p.courseCode} · {p.courseName}
                  {p.unread && <span className="ml-2 rounded-full bg-navy-900 px-2 py-0.5 text-xs text-white">New</span>}
                </p>
                <p className="mt-0.5 truncate text-sm text-slate-500">
                  {p.sentByMe ? `To ${names(p)}` : `From ${p.senderName}`} · intake {p.intake} · {fmtDateTime(p.createdAt)}
                </p>
              </div>
              <Decision action={p.decision} />
              <ChevronRight className="size-4 shrink-0 text-slate-400" />
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

function SharedPlanView({ planId }: { planId: string }) {
  const { data: plan, error } = useApiResource<SharedPlanDetail>(`/api/shared-plans/${planId}`);
  const [view, setView] = useState<"proposed" | "original">("proposed");
  const [expandedWeek, setExpandedWeek] = useState<string | null>(null);
  return (
    <div className="mx-auto max-w-6xl space-y-6 pb-12">
      <Link to="/shared-plans" className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 hover:text-slate-900">
        <ArrowLeft className="size-4" /> All shared plans
      </Link>
      {error && <p className="card border-rose-200 bg-rose-50 px-5 py-3 text-sm text-rose-700">{error}</p>}
      {!plan && !error && <p className="card p-10 text-center text-slate-500">Loading plan...</p>}
      {plan && (
        <>
          <section className="card p-6">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <h1 className="text-2xl font-bold">
                {plan.courseCode} · {plan.courseName}
              </h1>
              <Decision action={plan.decision} />
            </div>
            <p className="mt-2 text-sm text-slate-500">
              {plan.sentByMe ? "Sent by you" : `Sent by ${plan.senderName}`} to {names(plan)} on {fmtDateTime(plan.createdAt)}. Revision {plan.revision}, as it was when sent.
            </p>
            {plan.comment && <p className="mt-4 whitespace-pre-line rounded-xl bg-slate-50 p-4 text-sm text-slate-700">{plan.comment}</p>}
          </section>
          <SyllabusDocumentEditor
            document={plan.document}
            editing={false}
            view={view}
            onViewChange={setView}
            expandedWeek={expandedWeek}
            onExpand={setExpandedWeek}
            onChange={() => undefined}
          />
        </>
      )}
    </div>
  );
}
