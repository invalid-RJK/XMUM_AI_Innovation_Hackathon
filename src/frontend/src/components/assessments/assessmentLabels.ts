import type { AssessmentPlanStatus, CourseAssessmentKind } from "../../types/domain";

/** In the order they are shown. */
export const ASSESSMENT_KINDS: { kind: CourseAssessmentKind; one: string; many: string; style: string }[] = [
  { kind: "assignment", one: "Assignment", many: "Assignments", style: "bg-indigo-50 text-indigo-700 ring-indigo-200" },
  { kind: "quiz", one: "Quiz", many: "Quizzes", style: "bg-sky-50 text-sky-700 ring-sky-200" },
  { kind: "midterm", one: "Midterm", many: "Midterms", style: "bg-amber-50 text-amber-800 ring-amber-200" },
  { kind: "presentation", one: "Presentation", many: "Presentations", style: "bg-violet-50 text-violet-700 ring-violet-200" },
  { kind: "final_project", one: "Final project", many: "Final projects", style: "bg-emerald-50 text-emerald-700 ring-emerald-200" },
  { kind: "final_exam", one: "Final exam", many: "Final exams", style: "bg-rose-50 text-rose-700 ring-rose-200" },
];

export const PLAN_STATUS: Record<AssessmentPlanStatus, { label: string; style: string }> = {
  DRAFT: { label: "Draft", style: "bg-slate-100 text-slate-600" },
  DEPT_REVIEW: { label: "With head of department", style: "bg-amber-50 text-amber-700" },
  CHANGES_REQUESTED: { label: "Changes requested", style: "bg-orange-50 text-orange-600" },
  APPROVED: { label: "Approved", style: "bg-emerald-50 text-emerald-700" },
};
