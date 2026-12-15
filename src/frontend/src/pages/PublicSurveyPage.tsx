import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, CheckCircle2, Lock, LogIn, ShieldCheck } from "lucide-react";
import type { PublicSurvey } from "../types/domain";
import { SURVEY_PARTS } from "../components/survey/surveyParts";
import { api } from "../api/apiClient";
import { useApiResource } from "../hooks/useApiResource";
import { isLecturer, useSession } from "../state/sessionStore";
import { fmtDateTime } from "../utils/dateFormat";
import PageHero from "../components/common/PageHero";
import { BrandMark } from "../components/layout/AppShellLayout";
import SurveyQuestionField from "../components/survey/SurveyQuestionField";

type Answer = number | string | Record<string, number> | undefined;

/**
 * One survey, opened from a per-group link or a survey list. Student surveys need no sign-in;
 * lecturer surveys need a lecturer account (used only to allow one answer). No identity is stored with answers.
 */
export default function PublicSurveyPage() {
  const { token = "" } = useParams();
  const session = useSession();
  const { data: survey, error, errorStatus } = useApiResource<PublicSurvey>(`/api/public/surveys/${token}`);
  const lecturer = isLecturer(session?.user.role);
  const backTo = session ? { to: "/", label: lecturer ? "Back to my surveys" : "Back to portal" } : { to: "/surveys", label: "All open surveys" };
  const [answers, setAnswers] = useState<Record<string, Answer>>({});
  const [missing, setMissing] = useState<string[]>([]);
  const [submitError, setSubmitError] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  const submit = async () => {
    if (!survey) return;
    const gaps = survey.questions
      .filter((q) => q.required)
      .filter((q) => {
        const v = answers[q.key];
        if (q.kind === "week_grid") return Object.keys((v as Record<string, number>) ?? {}).length < (q.options.weeks?.length ?? 0);
        return v === undefined || v === "";
      })
      .map((q) => q.key);
    setMissing(gaps);
    if (gaps.length) {
      setSubmitError("Please answer every required question (unrated weeks are shaded).");
      document.getElementById(`q-${gaps[0]}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
      return;
    }
    setBusy(true);
    setSubmitError("");
    try {
      await api.post(`/api/public/surveys/${token}`, { answers });
      setDone(true);
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (e) {
      setSubmitError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const parts = SURVEY_PARTS.filter((p) => survey?.questions.some((q) => q.part === p.part));
  const groupLabel = survey?.group === "lecturer" ? "Lecturer" : "Student";

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="flex items-center justify-between border-b border-slate-200 bg-white px-8 pt-5">
        <BrandMark light={false} />
        <Link to={backTo.to} className="inline-flex items-center gap-1.5 pb-5 text-sm font-medium text-slate-500 hover:text-slate-900">
          <ArrowLeft className="size-4" /> {backTo.label}
        </Link>
      </header>
      <main className="mx-auto max-w-3xl space-y-6 px-6 py-8">
        {error && errorStatus === 401 ? (
          <Notice icon={<LogIn className="size-6" />} title="Lecturer survey" text="Sign in with your lecturer account to answer it. Your answers are still stored anonymously.">
            <Link to={`/login?next=${encodeURIComponent(`/s/${token}`)}`} className="btn-primary mt-6">
              <LogIn className="size-4" /> Sign in as lecturer
            </Link>
          </Notice>
        ) : (
          error && <Notice icon={<Lock className="size-6" />} title={errorStatus === 403 ? "Not available" : "Survey not found"} text={error} />
        )}
        {survey && (
          <PageHero
            eyebrow={`${groupLabel.toUpperCase()} WORKLOAD SURVEY`}
            title={`${survey.courseCode} · ${survey.courseName}`}
            subtitle={`Intake ${survey.intake}. Part 1 is about the timetable and your time, part 2 about how hard the course is. The course team uses both to improve the semester plan.`}
            stats={survey.deadline ? [{ value: fmtDateTime(survey.deadline), label: "CLOSES" }] : undefined}
          />
        )}

        {survey && (
          <div className="card flex items-start gap-3 px-5 py-4 text-sm text-slate-600">
            <ShieldCheck className="mt-0.5 size-5 shrink-0 text-emerald-600" />
            <p>
              <b>Anonymous.</b> Only your answers and the group “{groupLabel.toLowerCase()}” are stored, with no name, ID, email or IP address.
              Results are shown only in aggregate, and never for groups with too few responses.
              {survey.group === "lecturer" && " Your sign-in is used only to let you answer once; it is not saved with your answers."}
            </p>
          </div>
        )}

        {done || survey?.alreadySubmitted ? (
          <Notice icon={<CheckCircle2 className="size-6" />} title="Thank you!" text="Your response has been recorded. You can close this page." />
        ) : survey && !survey.open ? (
          <Notice icon={<Lock className="size-6" />} title="This survey is closed" text="The deadline has passed. Thank you for your interest." />
        ) : (
          survey && (
            <>
              {parts.map((p, n) => (
                <section key={p.part} className="space-y-6">
                  {parts.length > 1 && (
                    <div className="border-b border-slate-200 pb-4 pt-4">
                      <p className="label-caps">
                        PART {n + 1} OF {parts.length}
                      </p>
                      <h2 className="mt-1 text-2xl font-bold">{p.title}</h2>
                      <p className="mt-1 text-sm text-slate-500">{p.text}</p>
                    </div>
                  )}
                  {survey.questions.map(
                    (q, i) =>
                      q.part === p.part && (
                        <div key={q.key} id={`q-${q.key}`}>
                          <SurveyQuestionField
                            question={q}
                            index={i}
                            value={answers[q.key]}
                            invalid={missing.includes(q.key)}
                            onChange={(v) => setAnswers((a) => ({ ...a, [q.key]: v }))}
                          />
                        </div>
                      ),
                  )}
                </section>
              ))}
              {submitError && <p className="card border-rose-200 bg-rose-50 px-5 py-3 text-sm text-rose-700">{submitError}</p>}
              <div className="flex justify-end pb-12">
                <button onClick={submit} disabled={busy} className="btn-primary">
                  {busy ? "Submitting..." : "Submit anonymously"}
                </button>
              </div>
            </>
          )
        )}
      </main>
    </div>
  );
}

function Notice({ icon, title, text, children }: { icon: React.ReactNode; title: string; text: string; children?: React.ReactNode }) {
  return (
    <div className="card flex flex-col items-center px-6 py-14 text-center">
      <div className="grid size-12 place-items-center rounded-2xl bg-navy-900 text-white">{icon}</div>
      <h2 className="mt-4 text-xl font-semibold">{title}</h2>
      <p className="mt-1 text-slate-500">{text}</p>
      {children}
    </div>
  );
}
