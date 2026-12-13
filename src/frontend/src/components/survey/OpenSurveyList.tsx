import { Link } from "react-router-dom";
import { CalendarClock, CheckCircle2, ChevronRight, ClipboardList } from "lucide-react";
import type { OpenSurvey } from "../../types/domain";
import { fmtDateTime } from "../../utils/dateFormat";

/** Issued surveys a respondent can answer. Shows nothing about results or other groups. */
export default function OpenSurveyList({ surveys, emptyText }: { surveys: OpenSurvey[] | null; emptyText: string }) {
  if (!surveys) return <div className="card px-6 py-10 text-center text-slate-500">Loading surveys...</div>;
  if (!surveys.length) {
    return (
      <div className="card flex flex-col items-center px-6 py-12 text-center">
        <div className="grid size-12 place-items-center rounded-2xl bg-slate-100 text-slate-500">
          <ClipboardList className="size-6" />
        </div>
        <p className="mt-4 text-slate-500">{emptyText}</p>
      </div>
    );
  }
  return (
    <ul className="space-y-3">
      {surveys.map((s) => (
        <li key={s.token}>
          <Link
            to={`/s/${s.token}`}
            className="card flex items-center gap-4 px-5 py-4 transition hover:border-navy-700/30 hover:shadow-md"
          >
            <div className="grid size-11 shrink-0 place-items-center rounded-xl bg-navy-900 text-xs font-bold text-white">
              {s.courseCode.replace(/\d+/, "")}
            </div>
            <div className="min-w-0 flex-1">
              <p className="truncate font-semibold">
                {s.courseCode} · {s.courseName}
              </p>
              <p className="mt-0.5 flex flex-wrap items-center gap-x-3 text-sm text-slate-500">
                <span>Intake {s.intake}</span>
                {s.deadline && (
                  <span className="inline-flex items-center gap-1">
                    <CalendarClock className="size-3.5" /> Closes {fmtDateTime(s.deadline)}
                  </span>
                )}
              </p>
            </div>
            {s.submitted ? (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700 ring-1 ring-inset ring-emerald-200">
                <CheckCircle2 className="size-3.5" /> Answered
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 text-sm font-semibold text-navy-900">
                Answer <ChevronRight className="size-4" />
              </span>
            )}
          </Link>
        </li>
      ))}
    </ul>
  );
}
