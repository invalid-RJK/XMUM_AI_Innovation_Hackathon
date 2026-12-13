import type { ProposalStatus, StaffRole, WorkflowAction } from "../../types/domain";

export const PROPOSAL_STATUS_LABELS: Record<ProposalStatus, string> = {
  PROPOSED: "Proposal drafted",
  LECTURER_REVIEW: "Lecturer review",
  DEPT_REVIEW: "Head of Dept. review",
  REGISTRAR_REVIEW: "Registrar review",
  REVISION_REQUESTED: "Revision requested",
  APPROVED: "Approved",
  REJECTED: "Rejected",
};

/** Ordered approval stages for the stepper. */
export const WORKFLOW_STEPS: { status: ProposalStatus; label: string; owner: StaffRole }[] = [
  { status: "PROPOSED", label: "Proposed", owner: "admin" },
  { status: "LECTURER_REVIEW", label: "Lecturer", owner: "lecturer" },
  { status: "DEPT_REVIEW", label: "Head of Dept.", owner: "dept_head" },
  { status: "REGISTRAR_REVIEW", label: "Registrar", owner: "registrar" },
  { status: "APPROVED", label: "Approved", owner: "registrar" },
];

export const ACTION_LABELS: Record<WorkflowAction, string> = {
  submit: "Submit for review",
  approve: "Approve",
  request_revision: "Request revision",
  reject: "Reject",
};
