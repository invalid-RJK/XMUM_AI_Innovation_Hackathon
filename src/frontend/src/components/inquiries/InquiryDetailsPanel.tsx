import { useState } from "react";
import { ArrowLeft, Check, Copy, ExternalLink, FlaskConical, GraduationCap, Presentation, Rocket, Trash2, Zap } from "lucide-react";
import type { Group, Inquiry } from "../../types/domain";
import { api } from "../../api/apiClient";
import { canManageInquiries, useSession } from "../../state/sessionStore";
import { fmtDateTime, timeLeft, toLocalInput } from "../../utils/dateFormat";
import InquiryStatusBadge from "../common/InquiryStatusBadge";
import SurveyQuestionsEditor from "./SurveyQuestionsEditor";

interface Props {
  inquiry: Inquiry;
  now: number;
  onClose: () => void;
  onChanged: (updated: Inquiry | null) => void;
  onCloseInquiryNow: () => void;
}

const DEADLINE_PRESETS: { label: string; ms: number }[] = [
  { label: "2 min (demo)", ms: 2 * 60_000 },
  { label: "1 day", ms: 86_400_000 },
  { label: "3 days", ms: 3 * 86_400_000 },
  { label: "1 week", ms: 7 * 86_400_000 },
  { label: "2 weeks", ms: 14 * 86_400_000 },
];

/**
 * Slide-over details panel (references/inquiry-details-panel-template.png).
 * Course code/name, intake, deadline, then overall submission statistics.
 */
export default function InquiryDetailsPanel({ inquiry, now, onClose, onChanged, onCloseInquiryNow }: Props) {
  const session = useSession();
  const role = session?.user.role;
  const manage = canManageInquiries(role);
  const [deadline, setDeadline] = useState(toLocalInput(inquiry.deadline ? new Date(inquiry.deadline) : new Date(now + 7 * 86_400_000)));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState<Group | null>(null);

  const groups = (["student", "lecturer"] as Group[]).filter((g) => inquiry.audiences.includes(g));
  const totalInvited = groups.reduce((s, g) => s + inquiry.invited[g], 0);
  const totalSubmitted = groups.reduce((s, g) => s + inquiry.responses[g], 0);
  const needsApproval = inquiry.status === "planned" && !inquiry.questions.approvedAt;

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const saveDeadline = () =>
    run(async () => {
      const d = new Date(deadline);
      if (Number.isNaN(d.getTime())) throw new Error("Pick a valid date and time.");
      onChanged(await api.put<Inquiry>(`/api/inquiries/${inquiry.id}/deadline`, { deadline: d.toISOString() }));
    });

  const remove = () => {
    if (!confirm(`Delete the ${inquiry.courseCode} inquiry for intake ${inquiry.intake}?`)) return;
    void run(async () => {
      await api.del(`/api/inquiries/${inquiry.id}`);
      onChanged(null);
      onClose();
    });
  };

  const simulate = (group: Group) =>
    run(async () => {
      onChanged(await api.post<Inquiry>(`/api/inquiries/${inquiry.id}/simulate-responses`, { group, count: group === "student" ? 15 : 1 }));
    });

  const copyLink = async (g: Group) => {
    await navigator.clipboard.writeText(inquiry.surveyLinks[g] ?? "");
    setCopied(g);
    setTimeout(() => setCopied(null), 1500);
  };

  return (
    <div className="fixed inset-0 z-30 flex justify-end bg-slate-900/50 animate-fade-in" onClick={onClose}>
      <aside className="flex h-full w-full max-w-4xl flex-col bg-slate-50 shadow-2xl animate-slide-in" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between border-b border-slate-200 bg-white px-8 py-4">
          <div className="flex items-center gap-4">
            <button onClick={onClose} className="flex items-center gap-3 text-lg font-semibold">
              <ArrowLeft className="size-5" /> Inquiry Details
            </button>
            <InquiryStatusBadge status={inquiry.status} />
          </div>
          {manage && (
            <button onClick={remove} disabled={busy} className="flex items-center gap-1.5 text-sm text-rose-600 hover:underline">
              <Trash2 className="size-4" /> Delete
            </button>
          )}
        </div>

        <div className="flex-1 space-y-6 overflow-auto px-4 py-6 sm:px-8 sm:py-8">
          <section className="card overflow-hidden">
            <table className="w-full text-sm">
              <tbody>
                <tr className="border-b border-slate-200 max-sm:grid max-sm:grid-cols-[7rem_1fr]">
                  <Th>Course Code</Th>
                  <Td>{inquiry.courseCode}</Td>
                  <Th>Course Name</Th>
                  <Td>{inquiry.courseName}</Td>
                </tr>
                <tr className="border-b border-slate-200 max-sm:grid max-sm:grid-cols-[7rem_1fr]">
                  <Th>Intake</Th>
                  <Td>{inquiry.intake}</Td>
                  <Th>Deadline</Th>
                  <Td>
                    {inquiry.deadline ? (
                      <>
                        {fmtDateTime(inquiry.deadline)}
                        {inquiry.status === "ongoing" && (
                          <span className="ml-2 font-semibold text-emerald-700">· {timeLeft(inquiry.deadline, now)} left</span>
                        )}
                      </>
                    ) : (
                      <span className="text-slate-400">Not set</span>
                    )}
                  </Td>
                </tr>
                {manage && (
                  <tr className="max-sm:grid max-sm:grid-cols-[7rem_1fr]">
                    <Th>{inquiry.status === "planned" ? "Set Deadline" : "Change Deadline"}</Th>
                    <td colSpan={3} className="border-l border-slate-200 px-5 py-4">
                      <div className="flex flex-wrap items-center gap-3">
                        <input type="datetime-local" value={deadline} min={toLocalInput(new Date(now))} onChange={(e) => setDeadline(e.target.value)} className="field !w-auto" />
                        <button
                          onClick={saveDeadline}
                          disabled={busy || needsApproval}
                          title={needsApproval ? "Approve the survey questions below first." : undefined}
                          className="btn-primary !py-2.5 disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          {inquiry.status === "planned" ? (
                            <>
                              <Rocket className="size-4" /> Set deadline & launch
                            </>
                          ) : (
                            "Update deadline"
                          )}
                        </button>
                      </div>
                      {needsApproval && <p className="mt-2 text-xs text-amber-700">Approve the survey questions below before launching.</p>}
                      <div className="mt-3 flex flex-wrap gap-2">
                        {DEADLINE_PRESETS.map((p) => (
                          <button key={p.label} onClick={() => setDeadline(toLocalInput(new Date(Date.now() + p.ms)))} className="chip">
                            + {p.label}
                          </button>
                        ))}
                      </div>
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </section>

          {inquiry.status === "planned" && (
            <SurveyQuestionsEditor inquiry={inquiry} editable={manage} onChanged={(u) => onChanged(u)} />
          )}

          <section>
            <div className="mb-3 flex items-baseline justify-between">
              <h2 className="text-lg font-semibold">Overall Statistics</h2>
              <p className="text-sm text-slate-500">Anonymous: only the group tag is recorded.</p>
            </div>
            <div className="hero-surface flex flex-wrap items-center gap-10 px-8 py-6">
              <Stat value={totalSubmitted} label="SUBMITTED" />
              <Stat value={Math.max(0, totalInvited - totalSubmitted)} label="NOT SUBMITTED" />
              <Stat value={totalInvited} label="INVITED" />
              <Stat value={`${totalInvited ? Math.round((totalSubmitted / totalInvited) * 100) : 0}%`} label="RESPONSE RATE" />
            </div>
            <div className="mt-4 grid gap-4 md:grid-cols-2">
              {(["student", "lecturer"] as Group[]).map((g) => (
                <GroupStatsCard
                  key={g}
                  group={g}
                  surveyed={inquiry.audiences.includes(g)}
                  submitted={inquiry.responses[g]}
                  invited={inquiry.invited[g]}
                  planned={inquiry.status === "planned"}
                />
              ))}
            </div>
          </section>
          {error && <p className="text-sm text-rose-600">{error}</p>}
        </div>

        {inquiry.status === "ongoing" && (
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 bg-white px-8 py-4">
            <div className="flex flex-wrap gap-2">
              {groups.map((g) => (
                <span key={g} className="inline-flex overflow-hidden rounded-xl border border-slate-200">
                  <span className="bg-slate-50 px-3 py-2 text-xs font-semibold text-slate-600">{g === "student" ? "Student" : "Lecturer"} link</span>
                  <button onClick={() => copyLink(g)} className="border-l border-slate-200 px-2.5 hover:bg-slate-50" title="Copy link">
                    {copied === g ? <Check className="size-4 text-emerald-600" /> : <Copy className="size-4" />}
                  </button>
                  <a href={inquiry.surveyLinks[g]} target="_blank" rel="noreferrer" className="border-l border-slate-200 px-2.5 py-2 hover:bg-slate-50" title="Open survey">
                    <ExternalLink className="size-4" />
                  </a>
                </span>
              ))}
              {role === "admin" &&
                groups.map((g) => (
                  <button key={`sim-${g}`} onClick={() => simulate(g)} disabled={busy} className="chip inline-flex items-center gap-1.5" title="Demo only">
                    <FlaskConical className="size-3.5" /> + simulated {g === "student" ? "students" : "lecturer"}
                  </button>
                ))}
            </div>
            {manage && (
              <button onClick={onCloseInquiryNow} disabled={busy} className="btn-ghost">
                <Zap className="size-4" /> Close inquiry now
              </button>
            )}
          </div>
        )}
      </aside>
    </div>
  );
}

function Th({ children }: { children: React.ReactNode }) {
  return <th className="bg-slate-50 px-4 sm:w-1/5 sm:px-5 py-4 text-left align-top font-normal text-slate-700">{children}</th>;
}
function Td({ children }: { children: React.ReactNode }) {
  return <td className="min-w-0 border-l border-slate-200 px-4 sm:w-[30%] sm:px-5 py-4 align-top font-medium">{children}</td>;
}

function Stat({ value, label }: { value: React.ReactNode; label: string }) {
  return (
    <div className="relative">
      <p className="text-3xl font-bold">{value}</p>
      <p className="mt-1 text-xs tracking-widest text-white/70">{label}</p>
    </div>
  );
}

function GroupStatsCard({ group, surveyed, submitted, invited, planned }: { group: Group; surveyed: boolean; submitted: number; invited: number; planned: boolean }) {
  const Icon = group === "student" ? GraduationCap : Presentation;
  const pct = invited ? Math.min(100, Math.round((submitted / invited) * 100)) : 0;
  return (
    <div className="card p-5">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="grid size-10 place-items-center rounded-xl bg-navy-900 text-white">
            <Icon className="size-5" />
          </div>
          <p className="font-semibold">{group === "student" ? "Students" : "Lecturers"}</p>
        </div>
        {surveyed && <span className="text-sm font-semibold text-slate-600">{pct}%</span>}
      </div>
      {!surveyed ? (
        <p className="mt-6 text-sm text-slate-400">Not surveyed in this inquiry.</p>
      ) : (
        <>
          <div className="mt-5 h-2.5 overflow-hidden rounded-full bg-slate-100">
            <div className="h-full rounded-full bg-emerald-500 transition-all" style={{ width: `${pct}%` }} />
          </div>
          <dl className="mt-5 grid grid-cols-3 gap-3 text-center">
            <Cell label="SUBMITTED" value={submitted} cls="text-emerald-600" />
            <Cell label="NOT YET" value={Math.max(0, invited - submitted)} cls="text-orange-500" />
            <Cell label="INVITED" value={invited} cls="text-slate-900" />
          </dl>
          {planned && <p className="mt-4 text-xs text-slate-500">Collection starts when you launch the inquiry.</p>}
        </>
      )}
    </div>
  );
}

function Cell({ label, value, cls }: { label: string; value: number; cls: string }) {
  return (
    <div className="rounded-xl bg-slate-50 py-3">
      <dd className={`text-2xl font-bold ${cls}`}>{value}</dd>
      <dt className="label-caps mt-1">{label}</dt>
    </div>
  );
}
