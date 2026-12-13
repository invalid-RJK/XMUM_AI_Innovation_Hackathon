import { Link } from "react-router-dom";
import { ShieldCheck } from "lucide-react";
import type { OpenSurvey } from "../types/domain";
import { useApiResource } from "../hooks/useApiResource";
import { useSession } from "../state/sessionStore";
import PageHero from "../components/common/PageHero";
import { BrandMark } from "../components/layout/AppShellLayout";
import OpenSurveyList from "../components/survey/OpenSurveyList";

/** Public list of the student surveys issued right now. Students have no accounts and stay anonymous. */
export default function OpenSurveysPage() {
  const session = useSession();
  const { data: surveys, error } = useApiResource<OpenSurvey[]>("/api/public/surveys", 60000);

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="flex items-center justify-between border-b border-slate-200 bg-white px-8 pt-5">
        <BrandMark light={false} />
        <Link to={session ? "/" : "/login"} className="pb-5 text-sm font-medium text-slate-500 hover:text-slate-900">
          {session ? "Back to portal" : "Staff sign-in"}
        </Link>
      </header>
      <main className="mx-auto max-w-3xl space-y-6 px-6 py-8">
        <PageHero
          eyebrow="STUDENT WORKLOAD SURVEYS"
          title="Open surveys"
          subtitle="Pick your course and tell the course team how heavy each week is, so deadlines can be spread more fairly."
          stats={[{ value: surveys ? surveys.length : "–", label: "OPEN NOW" }]}
        />
        <div className="card flex items-start gap-3 px-5 py-4 text-sm text-slate-600">
          <ShieldCheck className="mt-0.5 size-5 shrink-0 text-emerald-600" />
          <p>
            <b>Anonymous.</b> You don't sign in. Only your answers and the group “student” are stored, with no name, ID, email or IP address.
          </p>
        </div>
        {error && <p className="card border-rose-200 bg-rose-50 px-5 py-3 text-sm text-rose-700">{error}</p>}
        <OpenSurveyList surveys={surveys} emptyText="No student surveys are open right now." />
      </main>
    </div>
  );
}
