import { useNavigate } from "react-router-dom";
import { FileText, FileType2, Upload, Users } from "lucide-react";
import type { CourseSummary } from "../types/domain";
import { useApiResource } from "../hooks/useApiResource";
import { canManageInquiries, useSession } from "../state/sessionStore";
import PageHero from "../components/common/PageHero";

/** All course syllabi the agent knows about (seeded or uploaded). */
export default function CourseSyllabiPage() {
  const navigate = useNavigate();
  const session = useSession();
  const { data: courses, error } = useApiResource<CourseSummary[]>("/api/courses");
  const uploaded = (courses ?? []).filter((c) => c.sourceKind).length;

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <PageHero
        eyebrow="COURSE SYLLABI"
        title="The original syllabi every proposal starts from."
        subtitle="Upload a syllabus as DOCX or PDF. Its weekly plan is extracted for review, and DOCX originals are edited in place when an approved syllabus is exported."
        stats={[
          { value: courses?.length ?? "–", label: "COURSES" },
          { value: uploaded, label: "UPLOADED FILES" },
        ]}
        aside={
          canManageInquiries(session?.user.role) && (
            <button
              onClick={() => navigate("/courses/upload")}
              className="inline-flex items-center gap-2 rounded-xl bg-white px-5 py-3 text-sm font-semibold text-navy-900 shadow-lg hover:bg-slate-100"
            >
              <Upload className="size-4" /> Upload Syllabus
            </button>
          )
        }
      />

      {error && <p className="card border-rose-200 bg-rose-50 px-5 py-3 text-sm text-rose-700">{error}</p>}

      <div className="grid gap-4 md:grid-cols-2">
        {(courses ?? []).map((c) => (
          <article key={c.code} className="card p-6">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <code className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs">{c.code}</code>
                <h3 className="mt-2 truncate text-lg font-semibold">{c.name}</h3>
                <p className="text-sm text-slate-500">{c.location || "No location"}</p>
              </div>
              <span
                className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ${
                  c.sourceKind ? "bg-indigo-50 text-indigo-700" : "bg-slate-100 text-slate-600"
                }`}
              >
                {c.sourceKind === "pdf" ? <FileText className="size-3.5" /> : <FileType2 className="size-3.5" />}
                {c.sourceFilename ?? "Demo catalogue"}
              </span>
            </div>
            <dl className="mt-5 grid grid-cols-4 gap-3 text-center">
              <Fact label="WEEKS" value={c.weeks} />
              <Fact label="CREDITS" value={c.credits} />
              <Fact label="STUDENTS" value={c.enrolledStudents} />
              <Fact label="STAFF" value={c.teachingStaff} icon={<Users className="size-3" />} />
            </dl>
            <p className="mt-3 text-center text-xs text-slate-500">
              {c.classesPerWeek} class{c.classesPerWeek === 1 ? "" : "es"} a week · {c.classMinutes} min each
            </p>
          </article>
        ))}
      </div>
    </div>
  );
}

function Fact({ label, value, icon }: { label: string; value: number; icon?: React.ReactNode }) {
  return (
    <div className="rounded-xl bg-slate-50 py-3">
      <dd className="text-xl font-bold">{value}</dd>
      <dt className="label-caps mt-1 flex items-center justify-center gap-1">{icon}{label}</dt>
    </div>
  );
}
