import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, ChevronRight, Inbox, LoaderCircle, Search, Send } from "lucide-react";
import type { ClosedInquiryPlan, ProposalStatus, SharedPlan, SharedPlanDetail, WorkflowAction } from "../types/domain";
import { useApiResource } from "../hooks/useApiResource";
import { isLecturer, ROLE_LABELS, useSession } from "../state/sessionStore";
import { fmtDateTime } from "../utils/dateFormat";
import PageHero from "../components/common/PageHero";
import { PROPOSAL_STATUS_LABELS } from "../components/proposals/proposalStatus";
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

/**
 * Where closed inquiries go: the list of plans in approval, with those the signed-in role must act on first,
 * plus the reviews lecturers sent. With an id: one sent review, as it was when sent.
 */
export default function SharedPlansPage() {
  const { planId } = useParams();
  return planId ? <SharedPlanView key={planId} planId={planId} /> : <SharedPlanList />;
}

function Decision({ action }: { action: WorkflowAction }) {
  return <span className={`shrink-0 rounded-full px-3 py-1 text-xs font-semibold ${DECISION_STYLES[action]}`}>{DECISION_LABELS[action]}</span>;
}

const names = (p: SharedPlan) => p.recipients.map((r) => r.name).join(", ");

/** Colour of the approval status, as on the proposal page. */
const STATUS_PILL: Record<ProposalStatus, string> = {
  PROPOSED: "bg-indigo-50 text-indigo-700",
  LECTURER_REVIEW: "bg-amber-50 text-amber-700",
  DEPT_REVIEW: "bg-amber-50 text-amber-700",
  REGISTRAR_REVIEW: "bg-amber-50 text-amber-700",
  REVISION_REQUESTED: "bg-orange-50 text-orange-600",
  APPROVED: "bg-emerald-50 text-emerald-700",
  REJECTED: "bg-rose-50 text-rose-700",
};
const isDone = (p: ClosedInquiryPlan) => p.status === "APPROVED" || p.status === "REJECTED";

function SharedPlanList() {
  const role = useSession()?.user.role;
  const { data: plans, error } = useApiResource<ClosedInquiryPlan[]>("/api/proposals", 5000);
  const { data: sent, error: sentError } = useApiResource<SharedPlan[]>("/api/shared-plans", 30000);
  const [query, setQuery] = useState("");
  const lecturer = isLecturer(role);

  const q = query.trim().toLowerCase();
  const matches = (p: { courseCode: string; courseName: string; intake: string }) =>
    `${p.courseCode} ${p.courseName} ${p.intake}`.toLowerCase().includes(q);
  const all = plans ?? [];
  const found = all.filter(matches);
  const reviews = (sent ?? []).filter(matches);
  const count = (test: (p: ClosedInquiryPlan) => boolean) => (plans ? all.filter(test).length : "–");

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHero
        eyebrow="SHARED PLANS"
        title="Closed inquiries, ready for approval."
        subtitle={
          lecturer
            ? "Proposed course plans appear here when they reach the lecturer review."
            : "When an inquiry closes, its proposed course plan moves here and goes to the lecturer, the head of department and the registrar."
        }
        stats={[
          { value: count((p) => p.myTurn), label: "WAITING FOR YOU" },
          ...(lecturer
            ? []
            : [
                { value: count((p) => !p.myTurn && !isDone(p)), label: "WITH OTHERS" },
                { value: count((p) => p.status === "APPROVED"), label: "APPROVED" },
              ]),
        ]}
      />

      {(error || sentError) && <p className="card border-rose-200 bg-rose-50 px-5 py-3 text-sm text-rose-700">{error || sentError}</p>}

      {all.length + (sent?.length ?? 0) > 3 && (
        <div className="relative">
          <Search className="absolute left-4 top-1/2 size-4 -translate-y-1/2 text-slate-400" />
          <input value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Search plans" placeholder="Search by course code, name or intake..." className="field !pl-11" />
        </div>
      )}

      {!plans && !error && <p className="card p-10 text-center text-slate-500">Loading plans...</p>}
      {plans && (
        <>
          <PlanSection
            title={role === "admin" ? "WAITING FOR YOU TO SUBMIT" : "WAITING FOR YOUR APPROVAL"}
            plans={found.filter((p) => p.myTurn)}
            emptyText={q ? "No plan waiting for you matches this search." : "Nothing is waiting for you right now."}
            lecturer={lecturer}
          />
          <PlanSection title="WITH OTHERS" plans={found.filter((p) => !p.myTurn && !isDone(p))} lecturer={lecturer} />
          <PlanSection title="COMPLETED" plans={found.filter(isDone)} lecturer={lecturer} />
        </>
      )}

      {reviews.length > 0 && (
        <section className="space-y-3">
          <h2 className="label-caps">{lecturer ? "REVIEWS YOU SENT OR RECEIVED" : "REVIEWS SENT TO YOU"}</h2>
          <ul className="space-y-3">
            {reviews.map((p) => (
              <li key={p.id}>
                <Link to={`/shared-plans/${p.id}`} className={ROW}>
                  {p.sentByMe ? <Send className="size-5 shrink-0 text-slate-400" /> : <Inbox className="size-5 shrink-0 text-slate-400" />}
                  <div className="min-w-0 flex-1 basis-48">
                    <p className="font-semibold">
                      {p.courseCode} · {p.courseName}
                      {p.unread && <span className="ml-2 rounded-full bg-navy-900 px-2 py-0.5 text-xs text-white">New</span>}
                    </p>
                    <p className="mt-0.5 text-sm text-slate-500">
                      {p.sentByMe ? `To ${names(p)}` : `From ${p.senderName}`} · intake {p.intake} · {fmtDateTime(p.createdAt)}
                    </p>
                  </div>
                  <Decision action={p.decision} />
                  <ChevronRight className="size-4 shrink-0 text-slate-400" />
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

const ROW = "card flex flex-wrap items-center gap-x-4 gap-y-3 px-5 py-4 transition hover:border-navy-700/30 hover:shadow-md";

/** Closed inquiries at one point of the approval. Without `emptyText` an empty section is left out. */
function PlanSection({ title, plans, emptyText, lecturer }: { title: string; plans: ClosedInquiryPlan[]; emptyText?: string; lecturer: boolean }) {
  if (!plans.length && !emptyText) return null;
  return (
    <section className="space-y-3">
      <h2 className="label-caps">{title}</h2>
      {!plans.length && <p className="card border-dashed px-5 py-6 text-center text-sm text-slate-500">{emptyText}</p>}
      <ul className="space-y-3">
        {plans.map((p) => {
          const content = (
            <>
              <div className="min-w-0 flex-1 basis-56">
                <p className="font-semibold">
                  {p.courseCode} · {p.courseName}
                </p>
                <p className="mt-0.5 text-sm text-slate-500">
                  Intake {p.intake} ·{" "}
                  {p.status
                    ? `revision ${p.revision} · ${p.changedWeeks} week${p.changedWeeks === 1 ? "" : "s"} changed · updated ${fmtDateTime(p.updatedAt)}`
                    : `closed ${fmtDateTime(p.updatedAt)}`}
                </p>
              </div>
              {p.status ? (
                <span className={`shrink-0 rounded-full px-3 py-1 text-xs font-semibold ${STATUS_PILL[p.status]}`}>
                  {!p.myTurn && p.stageOwner ? `Waiting for: ${ROLE_LABELS[p.stageOwner]}` : PROPOSAL_STATUS_LABELS[p.status]}
                </span>
              ) : (
                <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-600">
                  <LoaderCircle className="size-3.5 animate-spin" /> Drafting the plan
                </span>
              )}
            </>
          );
          return (
            <li key={p.inquiryId}>
              {p.status ? (
                <Link to={lecturer ? `/reviews/${p.inquiryId}` : `/syllabus/${p.inquiryId}`} className={ROW}>
                  {content}
                  <span className="inline-flex shrink-0 items-center gap-1 text-sm font-semibold text-navy-900">
                    {p.myTurn ? "Review" : "Open"} <ChevronRight className="size-4" />
                  </span>
                </Link>
              ) : (
                <div className="card flex flex-wrap items-center gap-x-4 gap-y-3 px-5 py-4">{content}</div>
              )}
            </li>
          );
        })}
      </ul>
    </section>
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
