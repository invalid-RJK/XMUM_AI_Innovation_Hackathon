import { EyeOff, MessageSquareQuote, Sparkles, TriangleAlert } from "lucide-react";
import type { FeedbackAnalysis, SurveyInsights } from "../../types/domain";
import { SURVEY_PARTS } from "../survey/surveyParts";
import { ScaleMarker, ShareBar, WeekSharesChart } from "./FeedbackVisuals";

/** What the lecturers said: trigger result, survey averages and comment themes. */
export default function FeedbackSummaryPanel({ analysis, baselineText }: { analysis: FeedbackAnalysis; baselineText: string }) {
  const lecturers = analysis.groups.lecturer;
  const survey = analysis.survey?.lecturer;
  const mostMentions = Math.max(0, ...analysis.themes.map((t) => t.count));
  return (
    <section className="card p-6">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg font-semibold">What lecturers said</h2>
        <p className="text-xs text-slate-500">
          {analysis.method === "llm" ? "Themes clustered by the AI agent from anonymized comments" : "Analysis: rule-based"}. Results are hidden below the response minimum.
        </p>
      </div>
      {analysis.overview && (
        <p className="mt-3 flex gap-2 rounded-xl bg-amber-50/60 p-3 text-sm text-slate-700">
          <Sparkles className="mt-0.5 size-4 shrink-0 text-amber-500" /> {analysis.overview}
        </p>
      )}

      {!lecturers ? (
        <p className="mt-4 rounded-xl bg-slate-50 px-4 py-3 text-sm text-slate-600">Lecturers were not surveyed in this inquiry, so there is nothing to show.</p>
      ) : (
        <div className="mt-4 rounded-xl border border-slate-200 p-4">
          <div className="flex items-start justify-between gap-3">
            <p className="text-sm text-slate-600">
              {lecturers.responses} of {lecturers.invited} responded{lecturers.suppressed ? ` (need ${lecturers.requiredResponses})` : ""}. {lecturers.reason}
            </p>
            {lecturers.suppressed ? (
              <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-600">
                <EyeOff className="size-3.5" /> Suppressed
              </span>
            ) : lecturers.fired ? (
              <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-orange-50 px-2.5 py-1 text-xs font-semibold text-orange-600">
                <TriangleAlert className="size-3.5" /> Over threshold
              </span>
            ) : (
              <span className="shrink-0 rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700">Within threshold</span>
            )}
          </div>
          {!lecturers.suppressed && lecturers.overallShare !== null && (
            <p className="mt-1 text-sm text-slate-600">
              {Math.round(lecturers.overallShare * 100)}% rated the course overall {baselineText}.
              {lecturers.flaggedWeeks.length > 0 && <> Flagged weeks: <b>{lecturers.flaggedWeeks.join(", ")}</b>.</>}
            </p>
          )}
          {!lecturers.suppressed && (
            <div className="grid gap-x-8 md:grid-cols-2">
              {lecturers.weekShares && (
                <WeekSharesChart title="Rated the week heavy, by week" shares={lecturers.weekShares} highlighted={lecturers.flaggedWeeks} highlightLabel="Flagged week" meaning="rated it heavy" />
              )}
              {survey && (
                <WeekSharesChart title="Find the topic hard, by week" shares={survey.topicShares} highlighted={survey.hardWeeks} highlightLabel="Hard topic" meaning="find the topic hard" />
              )}
            </div>
          )}
        </div>
      )}

      {survey && <SurveyAnswers survey={survey} />}

      {analysis.themes.length > 0 && (
        <div className="mt-5">
          <p className="label-caps">COMMENT THEMES</p>
          <div className="mt-3 grid gap-3 md:grid-cols-2">
            {analysis.themes.slice(0, 6).map((t) => (
              <div key={t.key} className="rounded-xl bg-slate-50 p-4">
                <div className="flex items-center justify-between gap-2">
                  <p className="font-semibold">{t.label}</p>
                  <span className="shrink-0 rounded-full bg-white px-2 py-0.5 text-xs font-semibold text-slate-600 ring-1 ring-slate-200">{t.count} mentions</span>
                </div>
                <ShareBar value={t.count} max={mostMentions} />
                {t.summary && <p className="mt-2 text-sm text-slate-600">{t.summary}</p>}
                {t.weeks.length > 0 && <p className="mt-1 text-xs text-slate-500">Weeks mentioned: {t.weeks.join(", ")}</p>}
                {t.examples.slice(0, 1).map((ex) => (
                  <p key={ex} className="mt-2 flex gap-2 text-sm italic text-slate-600">
                    <MessageSquareQuote className="mt-0.5 size-4 shrink-0 text-slate-400" /> “{ex}”
                  </p>
                ))}
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}

/** Average answers to both survey parts. */
function SurveyAnswers({ survey }: { survey: SurveyInsights }) {
  return (
    <div className="mt-5">
      <p className="label-caps">SURVEY AVERAGES</p>
      <div className="mt-3 grid gap-4 md:grid-cols-2">
        {SURVEY_PARTS.map((p) => (
          <div key={p.part} className="rounded-xl border border-slate-200 p-4 text-sm">
            <p className="font-semibold">{p.title}</p>
            {p.part === "difficulty" && (
              <p className="mt-2 text-slate-600">
                {survey.hardWeeks.length > 0 ? <>Hard topics: weeks <b>{survey.hardWeeks.join(", ")}</b>.</> : "No topic stands out as hard."}
              </p>
            )}
            <ul className="mt-3 space-y-4 text-slate-600">
              {p.part === "difficulty" && survey.courseDifficulty !== null && (
                <li>
                  <Answer prompt="Overall difficulty of the course" value={`${survey.courseDifficulty} / 5`} />
                  <ScaleMarker mean={survey.courseDifficulty} low="Very easy" high="Very hard" />
                </li>
              )}
              {survey.answers
                .filter((a) => a.part === p.part)
                .map((a) => (
                  <li key={a.key}>
                    <Answer prompt={a.prompt} value={a.kind === "number" ? `${a.mean} h` : `${a.mean} / 5`} />
                    {a.kind === "likert" && <ScaleMarker mean={a.mean} low="Strongly disagree" high="Strongly agree" />}
                  </li>
                ))}
            </ul>
          </div>
        ))}
      </div>
    </div>
  );
}

function Answer({ prompt, value }: { prompt: string; value: string }) {
  return (
    <div className="flex items-start justify-between gap-4">
      <span>{prompt}</span>
      <b className="shrink-0 text-slate-900">{value}</b>
    </div>
  );
}
