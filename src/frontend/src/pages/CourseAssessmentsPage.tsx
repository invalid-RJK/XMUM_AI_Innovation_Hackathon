import { Link, useNavigate } from "react-router-dom";
import { ChevronRight, Upload } from "lucide-react";
import type { CourseWithAssessments } from "../types/domain";
import { useApiResource } from "../hooks/useApiResource";
import { canManageInquiries, useSession } from "../state/sessionStore";
import PageHero from "../components/common/PageHero";
import { ASSESSMENT_KINDS, PLAN_STATUS } from "../components/assessments/assessmentLabels";

/** Every course with the state of its assessments; each course opens on its own page. */
export default function CourseAssessmentsPage() {
  const navigate = useNavigate();
  const session = useSession();
  const { data: courses, error } = useApiResource<CourseWithAssessments[]>("/api/course-assessments");
  const count = (status: string) => (courses ? courses.filter((c) => c.assessments?.status === status).length : "–");

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <PageHero
        eyebrow="COURSE ASSESSMENTS"
        title="Every course's assessments, ready to run."
        subtitle="Upload the proposed syllabus of a course to draft its assessments: questions with answers, marking criteria and marks. The head of department approves the final version."
        stats={[
          { value: courses?.length ?? "–", label: "COURSES" },
          { value: count("DEPT_REVIEW"), label: "WAITING FOR APPROVAL" },
          { value: count("APPROVED"), label: "APPROVED" },
        ]}
        aside={
          canManageInquiries(session?.user.role) && (
            <button
              onClick={() => navigate("/assessments/upload")}
              className="inline-flex items-center gap-2 rounded-xl bg-white px-5 py-3 text-sm font-semibold text-navy-900 shadow-lg hover:bg-slate-100"
            >
              <Upload className="size-4" /> Upload proposed syllabus
            </button>
          )
        }
      />

      {error && <p className="card border-rose-200 bg-rose-50 px-5 py-3 text-sm text-rose-700">{error}</p>}

      <div className="grid gap-4 md:grid-cols-2">
        {(courses ?? []).map((c) => (
          <Link key={c.code} to={`/assessments/${c.code}`} className="card flex min-w-0 flex-col p-6 transition hover:border-navy-700/30 hover:shadow-md">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <code className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs">{c.code}</code>
                <h2 className="mt-2 truncate text-lg font-semibold">{c.name}</h2>
                <p className="text-sm text-slate-500">
                  {c.weeks} weeks · {c.credits} credits · {c.enrolledStudents} students
                </p>
              </div>
              <span
                className={`shrink-0 rounded-full px-3 py-1 text-xs font-semibold ${c.assessments ? PLAN_STATUS[c.assessments.status].style : "bg-slate-100 text-slate-600"}`}
              >
                {c.assessments ? PLAN_STATUS[c.assessments.status].label : "No assessments yet"}
              </span>
            </div>
            <div className="mt-4 flex items-end justify-between gap-3">
              <div className="flex flex-wrap gap-1.5">
                {ASSESSMENT_KINDS.filter((k) => c.assessments?.kinds[k.kind]).map((k) => (
                  <span key={k.kind} className={`rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${k.style}`}>
                    {c.assessments!.kinds[k.kind]} {c.assessments!.kinds[k.kind] === 1 ? k.one : k.many}
                  </span>
                ))}
              </div>
              <ChevronRight className="size-4 shrink-0 text-slate-400" />
            </div>
          </Link>
        ))}
      </div>
    </div>
  );
}
