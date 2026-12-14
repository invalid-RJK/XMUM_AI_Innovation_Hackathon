/** Shapes returned by the FastAPI backend (src/backend/app/api/serializers.py). */

export type Group = "student" | "lecturer";
export type StaffRole = "admin" | "lecturer" | "dept_head" | "registrar";

export interface StaffUser {
  email: string;
  name: string;
  role: StaffRole;
}

export interface PlanWeek {
  week: number;
  topic: string;
  homework: string;
  due: string;
  hours: number;
}

export interface CourseSummary {
  code: string;
  name: string;
  location: string;
  credits: number;
  totalHours: number;
  classesPerWeek: number;
  classMinutes: number;
  enrolledStudents: number;
  teachingStaff: number;
  weeks: number;
  sourceFilename: string | null;
  sourceKind: "docx" | "pdf" | null;
}

export interface CourseDetail extends CourseSummary {
  purpose: string;
  objectives: string[];
  texts: string[];
  plan: PlanWeek[];
  holidayWeeks: number[];
}

/** Editable course payload (ingest preview -> save). */
export interface CourseDraft {
  code: string;
  name: string;
  location: string;
  credits: number;
  totalHours: number;
  classesPerWeek: number;
  classMinutes: number;
  purpose: string;
  objectives: string[];
  texts: string[];
  plan: PlanWeek[];
  holidayWeeks: number[];
  enrolledStudents: number;
  teachingStaff: number;
  uploadId?: string;
}

export interface SyllabusParsePreview {
  uploadId: string;
  filename: string;
  kind: "docx" | "pdf";
  method: string;
  semesterLine: string;
  finalExamLabel: string;
  warnings: string[];
  course: CourseDraft;
}

/**
 * planned: created, deadline not launched yet
 * ongoing: launched, collecting responses until the deadline
 * closed:  deadline reached (or closed early); syllabus proposal generated
 */
export type InquiryStatus = "planned" | "ongoing" | "closed";

export interface Inquiry {
  id: string;
  courseCode: string;
  courseName: string;
  intake: string;
  audiences: Group[];
  status: InquiryStatus;
  createdAt: string;
  createdBy: string;
  launchedAt: string | null;
  deadline: string | null;
  closedAt: string | null;
  threshold: { baseline: number; fraction: number; minResponses: number };
  invited: Record<Group, number>;
  responses: Record<Group, number>;
  surveyLinks: Partial<Record<Group, string>>;
  /** Who wrote the survey questions and whether an admin approved them (required to launch). */
  questions: { source: "llm" | "rule-based" | "mixed" | "edited" | null; approvedAt: string | null; approvedBy: string | null };
  proposalId: string | null;
  proposalStatus: ProposalStatus | null;
}

export type ProposalStatus =
  | "PROPOSED"
  | "LECTURER_REVIEW"
  | "DEPT_REVIEW"
  | "REGISTRAR_REVIEW"
  | "REVISION_REQUESTED"
  | "APPROVED"
  | "REJECTED";

export interface SyllabusWeek {
  id: string;
  week: number;
  date: string;
  topic: string;
  /** Internal: the deliverables in this week, joined with " + " (shown through `assessments`). */
  due: string;
  originalDue: string;
  originalHours: number;
  hours: number;
  changed: boolean;
  rationale: string | null;
}

export type AssessmentKind = "quiz" | "midterm" | "assignment" | "final_project" | "final_exam" | "other";

/** One dated assessment of the proposed syllabus. The final exam has no teaching week (exam period). */
export interface Assessment {
  id: string;
  name: string;
  kind: AssessmentKind;
  week: number | null;
  originalWeek: number | null;
  date: string;
  originalDate: string;
  /** Topics covered, e.g. "Week 3: Requirements Engineering". */
  scope: string[];
  /** Assignment tasks, or proposed final-project topics. */
  topics: string[];
  details: string;
  changed: boolean;
}

export interface SyllabusDocument {
  courseCode: string;
  courseName: string;
  location: string;
  intake: string;
  purpose: string;
  objectives: string[];
  texts: string[];
  classesPerWeek: number;
  classMinutes: number;
  weeks: SyllabusWeek[];
  assessments: Assessment[];
  /** Who wrote the assessment details. */
  assessmentMethod?: "llm" | "rule-based";
  finalExam: string;
}

export interface GroupAnalysis {
  responses: number;
  requiredResponses: number;
  invited: number;
  suppressed: boolean;
  fired: boolean;
  reason: string;
  flaggedWeeks: number[];
  overallShare: number | null;
  meanOverall: number | null;
  weekShares: Record<string, number> | null;
}

export interface FeedbackTheme {
  key: string;
  label: string;
  summary?: string;
  count: number;
  groups: Group[];
  weeks: number[];
  examples: string[];
}

export interface FeedbackAnalysis {
  groups: Partial<Record<Group, GroupAnalysis>>;
  themes: FeedbackTheme[];
  weekMentions: Record<string, number>;
  method: string;
  overview?: string;
  proposalMethod?: "llm" | "rule-based";
  validatorWarnings?: string[];
}

export type WorkflowAction = "submit" | "approve" | "request_revision" | "reject";

export interface ProposalReview {
  fromStatus: ProposalStatus;
  toStatus: ProposalStatus;
  action: WorkflowAction;
  actorEmail: string;
  actorRole: StaffRole;
  comment: string;
  createdAt: string;
}

export interface ScheduleProposal {
  id: string;
  inquiryId: string;
  status: ProposalStatus;
  approved: boolean;
  revision: number;
  document: SyllabusDocument;
  summary: string;
  triggered: boolean;
  analysis: FeedbackAnalysis;
  warnings: string[];
  changes: { item: string; fromWeek: number; toWeek: number; hours: number; rationale: string }[];
  reviews: ProposalReview[];
  allowedActions: { action: WorkflowAction; toStatus: ProposalStatus; commentRequired: boolean }[];
  canEdit: boolean;
  /** True when Claude is configured on the server ("Revise with agent"). */
  agentAvailable: boolean;
  stageOwner: string | null;
  sourceKind: "docx" | "pdf" | null;
  createdAt: string;
  updatedAt: string;
}

export interface AuditEntry {
  entity: string;
  action: string;
  actor: string;
  detail: Record<string, unknown>;
  createdAt: string;
}

export type QuestionKind = "week_grid" | "likert" | "number" | "text";

export interface SurveyQuestion {
  key: string;
  kind: QuestionKind;
  prompt: string;
  required: boolean;
  options: {
    weeks?: { week: number; topic: string; due: string }[];
    scale?: string[];
    min?: number;
    max?: number;
    maxLength?: number;
  };
}

export interface PublicSurvey {
  courseCode: string;
  courseName: string;
  intake: string;
  group: Group;
  status: InquiryStatus;
  open: boolean;
  deadline: string | null;
  questions: SurveyQuestion[];
  alreadySubmitted: boolean;
}

/** An issued (ongoing) survey a respondent can answer: GET /api/public/surveys, GET /api/lecturer/surveys. */
export interface OpenSurvey {
  courseCode: string;
  courseName: string;
  intake: string;
  deadline: string | null;
  token: string;
  /** Lecturer list only: this lecturer already answered. */
  submitted?: boolean;
}

/** A proposal waiting for the lecturer review stage: GET /api/proposals/pending-review. */
export interface PendingReview {
  proposalId: string;
  inquiryId: string;
  courseCode: string;
  courseName: string;
  intake: string;
  revision: number;
  changedWeeks: number;
  updatedAt: string;
}

/** GET /api/auth/options. Demo accounts are only listed on local/demo setups. */
export interface SignInOptions {
  demoAccounts: { email: string; role: StaffRole }[];
  demoPassword: string | null;
}
