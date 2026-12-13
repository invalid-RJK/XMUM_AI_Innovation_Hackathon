import { ArrowRight, BookOpen, CalendarRange, Hash, Users } from "lucide-react";
import type { Inquiry } from "../../types/domain";
import { dateParts, timeLeft } from "../../utils/dateFormat";
import InquiryStatusBadge, { STATUS_STYLES } from "../common/InquiryStatusBadge";
import { PROPOSAL_STATUS_LABELS } from "../proposals/proposalStatus";

interface Props {
  inquiry: Inquiry;
  now: number;
  onOpenDetails: () => void;
  onOpenSyllabus: () => void;
}

/** One row of the inquiry dashboard (event card in inquiry-dashboard-template.png). */
export default function InquiryListCard({ inquiry, now, onOpenDetails, onOpenSyllabus }: Props) {
  const start = dateParts(inquiry.launchedAt ?? inquiry.createdAt);
  const end = inquiry.deadline ? dateParts(inquiry.deadline) : null;
  const left = inquiry.deadline ? timeLeft(inquiry.deadline, now) : null;
  const daysLeft = inquiry.deadline ? (new Date(inquiry.deadline).getTime() - now) / 86_400_000 : 0;
  const audience = inquiry.audiences.map((g) => (g === "student" ? "Students" : "Lecturers")).join(" + ");
  const submitted = inquiry.responses.student + inquiry.responses.lecturer;

  return (
    <article className="card relative flex overflow-hidden transition hover:shadow-md">
      <span className={`absolute inset-y-0 left-0 w-1.5 ${STATUS_STYLES[inquiry.status].stripe}`} aria-hidden />

      <div className="flex w-44 shrink-0 items-center justify-center gap-2 border-r border-slate-200 pl-5 pr-3">
        <DateBlock label={inquiry.launchedAt ? "START" : "CREATED"} {...start} />
        <span className="text-slate-300">–</span>
        {end ? <DateBlock label="END" {...end} /> : <div className="w-12 text-center text-xs text-slate-400">No deadline</div>}
      </div>

      <div className="min-w-0 flex-1 px-6 py-5">
        <div className="flex flex-wrap gap-2">
          <InquiryStatusBadge status={inquiry.status} />
          {inquiry.status === "ongoing" && left && (
            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ${
                daysLeft < 7 ? "bg-orange-50 text-orange-600" : "bg-slate-100 text-slate-600"
              }`}
            >
              <span className={`size-1.5 rounded-full ${daysLeft < 7 ? "bg-orange-500" : "bg-slate-400"}`} /> {left} left
            </span>
          )}
          {inquiry.proposalStatus && (
            <span className="inline-flex items-center rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700">
              {PROPOSAL_STATUS_LABELS[inquiry.proposalStatus]}
            </span>
          )}
        </div>
        <h3 className="mt-2 truncate text-xl font-semibold">
          {inquiry.courseCode} · {inquiry.courseName}
        </h3>
        <dl className="mt-3 grid grid-cols-2 gap-x-8 gap-y-2 text-sm">
          <Meta icon={<Hash className="size-4" />} label="Code">
            <code className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs">{inquiry.courseCode}</code>
          </Meta>
          <Meta icon={<Users className="size-4" />} label="Audience">{audience}</Meta>
          <Meta icon={<CalendarRange className="size-4" />} label="Intake">{inquiry.intake}</Meta>
          <Meta icon={<BookOpen className="size-4" />} label="Submitted">{inquiry.status === "planned" ? "—" : submitted}</Meta>
        </dl>
      </div>

      <div className="flex w-64 shrink-0 flex-col items-end justify-between border-l border-slate-200 bg-slate-50/50 px-6 py-5">
        <div className="text-right">
          <p className="label-caps">{inquiry.status === "ongoing" ? "ENDS IN" : inquiry.status === "planned" ? "STARTS" : "INQUIRY ENDED"}</p>
          <p className="text-2xl font-bold">{inquiry.status === "ongoing" ? left : inquiry.status === "planned" ? "Not set" : "Closed"}</p>
        </div>
        {inquiry.status === "closed" ? (
          <button onClick={onOpenSyllabus} className="btn-primary">
            View Syllabus <ArrowRight className="size-4" />
          </button>
        ) : (
          <button onClick={onOpenDetails} className="btn-primary">
            {inquiry.status === "planned" ? "Set Up Deadline" : "Open Details"} <ArrowRight className="size-4" />
          </button>
        )}
      </div>
    </article>
  );
}

export function DateBlock({ label, month, day, year }: { label?: string; month: string; day: number; year: number }) {
  return (
    <div className="text-center">
      {label && <p className="text-[10px] font-semibold tracking-widest text-slate-500">{label}</p>}
      <p className="mt-1 text-xs font-semibold text-rose-500">{month}</p>
      <p className="text-3xl font-bold leading-none">{day}</p>
      <p className="mt-1 text-xs text-slate-500">{year}</p>
    </div>
  );
}

function Meta({ icon, label, children }: { icon: React.ReactNode; label: string; children: React.ReactNode }) {
  return (
    <div className="flex min-w-0 items-center gap-2">
      <span className="text-slate-400">{icon}</span>
      <dt className="text-slate-500">{label}</dt>
      <dd className="truncate font-medium">{children}</dd>
    </div>
  );
}
