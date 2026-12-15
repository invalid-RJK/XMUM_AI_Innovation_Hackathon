import { EyeOff, MessageSquareQuote, Sparkles, TriangleAlert } from "lucide-react";
import type { FeedbackAnalysis, Group, SurveyInsights } from "../../types/domain";
import { SURVEY_PARTS } from "../survey/surveyParts";
import { ScaleMarker, ShareBar, WeekSharesChart } from "./FeedbackVisuals";

/** What the anonymous respondents said: trigger result per group + comment themes. */
export default function FeedbackSummaryPanel({ analysis, baselineText }: { analysis: FeedbackAnalysis; baselineText: string }) {
  const groups = (["student", "lecturer"] as Group[]).filter((g) => analysis.groups[g]);
  const mostMentions = Math.max(0, ...analysis.themes.map((t) => t.count));
  return (
    <section className="card p-6">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg font-semibold">What respondents said</h2>
        <p className="text-xs text-slate-500">
          {analysis.method === "llm" ? "Themes clustered by the AI agent from anonymized comments" : "Analysis: rule-based"}. Groups below the response minimum are hidden.
        </p>
      </div>
      {analysis.overview && (
        <p className="mt-3 flex gap-2 rounded-xl bg-amber-50/60 p-3 text-sm text-slate-700">
          <Sparkles className="mt-0.5 size-4 shrink-0 text-amber-500" /> {analysis.overview}
        </p>
      )}

      <div className="mt-4 grid gap-4 md:grid-cols-2">
        {groups.map((g) => {
          const a = analysis.groups[g]!;
          const survey = analysis.survey?.[g];
          return (
            <div key={g} className="rounded-xl border border-slate-200 p-4">
              <div className="flex items-center justify-between">
                <p className="font-semibold">{g === "student" ? "Students" : "Lecturers"}</p>
                {a.suppressed ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-600">
                    <EyeOff className="size-3.5" /> Suppressed
                  </span>
                ) : a.fired ? (
                  <span className="inline-flex items-center gap-1 rounded-full bg-orange-50 px-2.5 py-1 text-xs font-semibold text-orange-600">
                    <TriangleAlert className="size-3.5" /> Over threshold
                  </span>
                ) : (
                  <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700">Within threshold</span>
                )}
              </div>
              <p className="mt-2 text-sm text-slate-600">
                {a.responses} of {a.invited} responded{a.suppressed ? ` (need ${a.requiredResponses})` : ""}. {a.reason}
              </p>
              {!a.suppressed && a.overallShare !== null && (
                <p className="mt-1 text-sm text-slate-600">
                  {Math.round(a.overallShare * 100)}% rated the course overall {baselineText}.
                  {a.flaggedWeeks.length > 0 && <> Flagged weeks: <b>{a.flaggedWeeks.join(", ")}</b>.</>}
                </p>
              )}
              {!a.suppressed && a.weekShares && (
                <WeekSharesChart title="Rated the week heavy, by week" shares={a.weekShares} highlighted={a.flaggedWeeks} highlightLabel="Flagged week" meaning="rated it heavy" />
              )}
              {!a.suppressed && survey && (
                <WeekSharesChart title="Find the topic hard, by week" shares={survey.topicShares} highlighted={survey.hardWeeks} highlightLabel="Hard topic" meaning="find the topic hard" />
              )}
            </div>
          );
        })}
      </div>

      {groups.map((g) => analysis.survey?.[g] && <SurveyAnswers key={g} group={g} survey={analysis.survey[g]} />)}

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

/** Average answers of one group to both survey parts. */
function SurveyAnswers({ group, survey }: { group: Group; survey: SurveyInsights }) {
  return (
    <div className="mt-5">
      <p className="label-caps">SURVEY AVERAGES · {group === "student" ? "STUDENTS" : "LECTURERS"}</p>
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
