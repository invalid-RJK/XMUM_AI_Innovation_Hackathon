import { useState } from "react";
import { Check, CircleX, RotateCcw, Send, ShieldCheck } from "lucide-react";
import type { ScheduleProposal, WorkflowAction } from "../../types/domain";
import { ROLE_LABELS } from "../../state/sessionStore";
import { fmtDateTime } from "../../utils/dateFormat";
import { ACTION_LABELS, PROPOSAL_STATUS_LABELS, WORKFLOW_STEPS } from "./proposalStatus";

interface Props {
  proposal: ScheduleProposal;
  busy: boolean;
  /** Set while the plan has unsaved edits: the decision would apply to the last saved version. */
  editing: boolean;
  /** Error of the page's last request, shown right above the buttons. */
  error: string;
  onAction: (action: WorkflowAction, comment: string) => Promise<void>;
  /** The page's own buttons (edit, export), in one row with the decision buttons. */
  children: React.ReactNode;
}

const ACTION_ICONS: Record<WorkflowAction, React.ReactNode> = {
  submit: <Send className="size-4" />,
  approve: <Check className="size-4" />,
  request_revision: <RotateCcw className="size-4" />,
  reject: <CircleX className="size-4" />,
};

/** End of the proposal page: approval stepper, review history and comment, then one row with every button. */
export default function ApprovalWorkflowPanel({ proposal, busy, editing, error: requestError, onAction, children }: Props) {
  const [comment, setComment] = useState("");
  const [commentError, setCommentError] = useState("");
  const status = proposal.status;
  const currentIndex =
    status === "REVISION_REQUESTED" ? 0 : status === "REJECTED" ? -1 : WORKFLOW_STEPS.findIndex((s) => s.status === status);

  const act = async (action: WorkflowAction, commentRequired: boolean) => {
    if (commentRequired && !comment.trim()) return setCommentError("Add a comment explaining your decision.");
    setCommentError("");
    try {
      await onAction(action, comment.trim());
      setComment("");
    } catch {
      // the page reports it through `error`
    }
  };
  const error = commentError || requestError;
  const canAct = proposal.allowedActions.length > 0;

  return (
    <>
    <section className="card p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="grid size-10 place-items-center rounded-xl bg-navy-900 text-white">
            <ShieldCheck className="size-5" />
          </div>
          <div>
            <h2 className="text-lg font-semibold">Approval workflow</h2>
            <p className="text-sm text-slate-500">
              The agent only proposes. Each stage needs the matching role. Revision {proposal.revision}.
            </p>
          </div>
        </div>
        <span
          className={`rounded-full px-3 py-1 text-xs font-semibold ${
            status === "APPROVED"
              ? "bg-emerald-50 text-emerald-700"
              : status === "REJECTED"
                ? "bg-rose-50 text-rose-700"
                : status === "REVISION_REQUESTED"
                  ? "bg-orange-50 text-orange-600"
                  : "bg-amber-50 text-amber-700"
          }`}
        >
          {PROPOSAL_STATUS_LABELS[status]}
        </span>
      </div>

      {/* stepper */}
      <ol className="mt-6 grid grid-cols-5 gap-2">
        {WORKFLOW_STEPS.map((step, i) => {
          const done = status === "APPROVED" || (currentIndex >= 0 && i < currentIndex);
          const current = i === currentIndex && status !== "APPROVED";
          return (
            <li key={step.status} className="flex flex-col items-center text-center">
              <div className="flex w-full items-center">
                <span className={`h-0.5 flex-1 ${i === 0 ? "invisible" : done || current ? "bg-navy-800" : "bg-slate-200"}`} />
                <span
                  className={`grid size-8 shrink-0 place-items-center rounded-full text-xs font-bold ${
                    done ? "bg-navy-900 text-white" : current ? "bg-white text-navy-900 ring-2 ring-navy-900" : "bg-slate-100 text-slate-400"
                  }`}
                >
                  {done ? <Check className="size-4" /> : i + 1}
                </span>
                <span className={`h-0.5 flex-1 ${i === WORKFLOW_STEPS.length - 1 ? "invisible" : done ? "bg-navy-800" : "bg-slate-200"}`} />
              </div>
              <p className={`mt-2 text-xs font-semibold ${current ? "text-navy-900" : "text-slate-500"}`}>{step.label}</p>
            </li>
          );
        })}
      </ol>
      {status === "REJECTED" && <p className="mt-4 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">This proposal was rejected. The original syllabus stays in force.</p>}
      {status === "REVISION_REQUESTED" && (
        <p className="mt-4 rounded-xl bg-orange-50 px-4 py-3 text-sm text-orange-700">
          A reviewer asked for changes. An admin can edit the syllabus and resubmit it.
        </p>
      )}

      {/* history */}
      {proposal.reviews.length > 0 && (
        <div className="mt-6">
          <p className="label-caps">HISTORY</p>
          <ul className="mt-3 space-y-2">
            {[...proposal.reviews].reverse().map((r, i) => (
              <li key={i} className="flex gap-3 text-sm">
                <span className="mt-1.5 size-2 shrink-0 rounded-full bg-navy-800" />
                <div>
                  <p>
                    <b>{ACTION_LABELS[r.action]}</b> by {r.actorEmail} ({ROLE_LABELS[r.actorRole]}) · {PROPOSAL_STATUS_LABELS[r.fromStatus]} → {PROPOSAL_STATUS_LABELS[r.toStatus]}
                  </p>
                  {r.comment && <p className="text-slate-600">“{r.comment}”</p>}
                  <p className="text-xs text-slate-400">{fmtDateTime(r.createdAt)}</p>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}

      {canAct ? (
        <label className="mt-6 block text-sm font-medium">
          Comment {proposal.allowedActions.some((a) => a.commentRequired) && <span className="font-normal text-slate-500">(required to request a revision or reject)</span>}
          <textarea value={comment} onChange={(e) => setComment(e.target.value)} rows={2} maxLength={4000} className="field mt-2 font-normal" placeholder="Optional for approval" />
        </label>
      ) : (
        status !== "APPROVED" &&
        status !== "REJECTED" && (
          <p className="mt-6 rounded-xl bg-slate-50 px-4 py-3 text-sm text-slate-600">
            Waiting for: <b>{proposal.stageOwner && proposal.stageOwner in ROLE_LABELS ? ROLE_LABELS[proposal.stageOwner as keyof typeof ROLE_LABELS] : proposal.stageOwner}</b>. Sign in with that role to act.
          </p>
        )
      )}
    </section>

    {error && <p className="card border-rose-200 bg-rose-50 px-5 py-3 text-sm text-rose-700">{error}</p>}

    <div className="flex flex-wrap items-center justify-end gap-3 pb-12">
      {children}
      {canAct &&
        !editing &&
        proposal.allowedActions.map((a) => (
          <button
            key={a.action}
            disabled={busy}
            onClick={() => act(a.action, a.commentRequired)}
            className={a.action === "approve" || a.action === "submit" ? "btn-primary" : a.action === "reject" ? "btn-ghost !text-rose-600" : "btn-ghost"}
          >
            {ACTION_ICONS[a.action]} {ACTION_LABELS[a.action]}
          </button>
        ))}
    </div>
    </>
  );
}
