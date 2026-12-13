import { Link } from "react-router-dom";
import { ChevronRight, FileCheck2 } from "lucide-react";
import type { OpenSurvey, PendingReview } from "../types/domain";
import { useApiResource } from "../hooks/useApiResource";
import { fmtDateTime } from "../utils/dateFormat";
import PageHero from "../components/common/PageHero";
import OpenSurveyList from "../components/survey/OpenSurveyList";

/**
 * A lecturer's whole view of the portal: the surveys currently issued to lecturers, and proposals
 * waiting for the lecturer review stage. Lecturers never see or set up inquiries.
 */
export default function LecturerHomePage() {
  const { data: surveys, error } = useApiResource<OpenSurvey[]>("/api/lecturer/surveys", 30000);
  const { data: reviews } = useApiResource<PendingReview[]>("/api/proposals/pending-review", 30000);
  const toAnswer = (surveys ?? []).filter((s) => !s.submitted).length;

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHero
        eyebrow="MY SURVEYS"
        title="Tell us how heavy your teaching weeks are."
        subtitle="These workload surveys are open now. Your answers are anonymous: only the group “lecturer” is stored with them, and each survey can be answered once."
        stats={[
          { value: surveys ? toAnswer : "–", label: "TO ANSWER" },
          { value: reviews ? reviews.length : "–", label: "TO REVIEW" },
        ]}
      />

      {error && <p className="card border-rose-200 bg-rose-50 px-5 py-3 text-sm text-rose-700">{error}</p>}

      <section className="space-y-3">
        <h2 className="label-caps">OPEN SURVEYS</h2>
        <OpenSurveyList surveys={surveys} emptyText="No surveys are open for lecturers right now." />
      </section>

      {reviews && reviews.length > 0 && (
        <section className="space-y-3">
          <h2 className="label-caps">PROPOSED SYLLABI WAITING FOR YOUR REVIEW</h2>
          <ul className="space-y-3">
            {reviews.map((r) => (
              <li key={r.proposalId}>
                <Link
                  to={`/syllabus/${r.inquiryId}`}
                  className="card flex items-center gap-4 px-5 py-4 transition hover:border-navy-700/30 hover:shadow-md"
                >
                  <div className="grid size-11 shrink-0 place-items-center rounded-xl bg-amber-50 text-amber-700 ring-1 ring-inset ring-amber-200">
                    <FileCheck2 className="size-5" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-semibold">
                      {r.courseCode} · {r.courseName}
                    </p>
                    <p className="mt-0.5 text-sm text-slate-500">
                      Intake {r.intake} · revision {r.revision} · {r.changedWeeks} week{r.changedWeeks === 1 ? "" : "s"} changed ·
                      updated {fmtDateTime(r.updatedAt)}
                    </p>
                  </div>
                  <span className="inline-flex items-center gap-1 text-sm font-semibold text-navy-900">
                    Review <ChevronRight className="size-4" />
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
