/** Shapes returned by the FastAPI backend (src/backend/app/api/serializers.py). */

/** Who answers surveys. */
export type Group = "lecturer";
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
  /** Assessment dates found in a syllabus exported by this portal, by assessment name. */
  dates: Record<string, string>;
  course: CourseDraft;
}

export type CourseAssessmentKind = "quiz" | "assignment" | "midterm" | "presentation" | "final_project" | "final_exam";
export type AssessmentPlanStatus = "DRAFT" | "DEPT_REVIEW" | "CHANGES_REQUESTED" | "APPROVED";

/** One full assessment of a course (Course Assessments pages). */
export interface CourseAssessment {
  id: string;
  name: string;
  kind: CourseAssessmentKind;
  /** null: held in the exam period. */
  week: number | null;
  date: string;
  /** Percent of the course grade. */
  weight: number;
  marks: number;
  minutes: number | null;
  instructions: string;
  scope: string[];
  questions: { question: string; answer: string; marks: number }[];
  criteria: { name: string; description: string; marks: number }[];
  method: "llm" | "template" | "edited";
}

export interface AssessmentPlan {
  id: string;
  courseCode: string;
  version: number;
  status: AssessmentPlanStatus;
  source: "upload" | "proposal" | "course";
  sourceFilename: string | null;
  weeks: { week: number; topic: string }[];
  items: CourseAssessment[];
  /** What must be fixed before the plan can be sent for approval. */
  problems: string[];
  canEdit: boolean;
  allowedActions: ("submit" | "approve" | "request_changes")[];
  reviews: { action: "submit" | "approve" | "request_changes"; actorEmail: string; actorRole: StaffRole; comment: string; createdAt: string }[];
  agentAvailable: boolean;
  updatedAt: string;
}

/** GET /api/course-assessments/:code */
export interface CourseAssessments {
  course: CourseSummary;
  plan: AssessmentPlan | null;
}

/** GET /api/course-assessments */
export interface CourseWithAssessments extends CourseSummary {
  assessments: { status: AssessmentPlanStatus; version: number; kinds: Partial<Record<CourseAssessmentKind, number>>; updatedAt: string } | null;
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
  status: InquiryStatus;
  createdAt: string;
  createdBy: string;
  launchedAt: string | null;
  deadline: string | null;
  closedAt: string | null;
  threshold: { baseline: number; fraction: number; minResponses: number };
  /** Lecturers invited, and how many have answered. */
  invited: number;
  responses: number;
  surveyLink: string;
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
  /** Missing on proposals drafted before topics were part of the proposal. */
  originalTopic?: string;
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
  /** Assignment tasks, proposed final-project topics, or the topics a midterm or final exam focuses on. */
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
  /** Aggregates of both survey parts, for groups with enough responses only. */
  survey?: Partial<Record<Group, SurveyInsights>>;
}

export interface SurveyInsights {
  courseDifficulty: number | null;
  /** Share of respondents who find each original week's topic hard or very hard. */
  topicShares: Record<string, number>;
  hardWeeks: number[];
  answers: { key: string; part: SurveyPart; prompt: string; kind: QuestionKind; mean: number }[];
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

/** Part 1: timetable and managing time around assessments. Part 2: how hard the course itself is. */
export type SurveyPart = "timetable" | "difficulty";

export interface SurveyQuestion {
  key: string;
  part: SurveyPart;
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
  status: InquiryStatus;
  open: boolean;
  deadline: string | null;
  questions: SurveyQuestion[];
  alreadySubmitted: boolean;
}

/** An issued (ongoing) survey a respondent can answer: GET /api/lecturer/surveys. */
export interface OpenSurvey {
  courseCode: string;
  courseName: string;
  intake: string;
  deadline: string | null;
  token: string;
  /** This lecturer already answered. */
  submitted: boolean;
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

/** A closed inquiry on its way through the approval: GET /api/proposals. */
export interface ClosedInquiryPlan {
  inquiryId: string;
  courseCode: string;
  courseName: string;
  intake: string;
  /** null while the plan is still being drafted. */
  status: ProposalStatus | null;
  revision: number;
  changedWeeks: number;
  stageOwner: StaffRole | null;
  /** The signed-in role has to act on it now. */
  myTurn: boolean;
  updatedAt: string;
}

/** A reviewed plan sent between staff: GET /api/shared-plans. */
export interface SharedPlan {
  id: string;
  courseCode: string;
  courseName: string;
  intake: string;
  revision: number;
  decision: WorkflowAction;
  comment: string;
  senderName: string;
  senderEmail: string;
  recipients: { email: string; name: string }[];
  sentByMe: boolean;
  unread: boolean;
  createdAt: string;
}

/** GET /api/shared-plans/:id: the plan as it was when it was sent. */
export interface SharedPlanDetail extends SharedPlan {
  document: SyllabusDocument;
}

/** GET /api/auth/options. Demo accounts are only listed on local/demo setups. */
export interface SignInOptions {
  demoAccounts: { email: string; role: StaffRole }[];
  demoPassword: string | null;
}
