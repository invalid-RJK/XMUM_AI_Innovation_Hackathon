import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, Check, ChevronDown, Download, FileText, FileType2, Lock, Pencil, Sparkles, TriangleAlert, X } from "lucide-react";
import type { Inquiry, ScheduleProposal, SyllabusDocument, WorkflowAction } from "../types/domain";
import { api } from "../api/apiClient";
import { useApiResource } from "../hooks/useApiResource";
import { isLecturer, useSession } from "../state/sessionStore";
import PageHero from "../components/common/PageHero";
import InquiryStatusBadge from "../components/common/InquiryStatusBadge";
import WorkloadChart from "../components/proposals/WorkloadChart";
import FeedbackSummaryPanel from "../components/proposals/FeedbackSummaryPanel";
import ApprovalWorkflowPanel from "../components/proposals/ApprovalWorkflowPanel";
import SyllabusDocumentEditor from "../components/proposals/SyllabusDocumentEditor";
import { PROPOSAL_STATUS_LABELS } from "../components/proposals/proposalStatus";

/** Proposed syllabus for a closed inquiry: analysis, approval workflow, edit and export. */
export default function SyllabusProposalPage() {
  const { inquiryId = "" } = useParams();
  const navigate = useNavigate();
  // Lecturers can't see inquiries; they open a proposal only while it waits for their review.
  const lecturer = isLecturer(useSession()?.user.role);
  const proposalRes = useApiResource<ScheduleProposal>(`/api/proposals/by-inquiry/${inquiryId}`);
  const { data: inquiry } = useApiResource<Inquiry>(lecturer ? null : `/api/inquiries/${inquiryId}`);
  const proposal = proposalRes.data;

  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<SyllabusDocument | null>(null);
  const [view, setView] = useState<"proposed" | "original">("proposed");
  const [expandedWeek, setExpandedWeek] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [exporting, setExporting] = useState<"" | "pdf" | "docx">("");
  const [error, setError] = useState("");

  if (proposalRes.error) {
    return (
      <div className="card mx-auto max-w-xl p-10 text-center">
        <p className="text-slate-600">{proposalRes.error}</p>
        <Link to="/" className="btn-primary mt-6">
          <ArrowLeft className="size-4" /> {lecturer ? "Back to my surveys" : "Back to inquiries"}
        </Link>
      </div>
    );
  }
  if (!proposal) return <div className="card mx-auto max-w-xl p-10 text-center text-slate-500">Loading proposal...</div>;

  const doc = editing && draft ? draft : proposal.document;
  const changedCount = doc.weeks.filter((w) => w.changed).length;
  const peakBefore = Math.max(...doc.weeks.map((w) => w.originalHours));
  const peakAfter = Math.max(...doc.weeks.map((w) => w.hours));

  const run = async (fn: () => Promise<ScheduleProposal | void>) => {
    setBusy(true);
    setError("");
    try {
      const updated = await fn();
      if (updated) proposalRes.setData(updated);
    } catch (e) {
      setError((e as Error).message);
      throw e;
    } finally {
      setBusy(false);
    }
  };

  const save = () =>
    run(async () => {
      const updated = await api.put<ScheduleProposal>(`/api/proposals/${proposal.id}/document`, { document: draft });
      setEditing(false);
      setDraft(null);
      return updated;
    }).catch(() => undefined);

  const onAction = async (action: WorkflowAction, comment: string) => {
    await run(() => api.post<ScheduleProposal>(`/api/proposals/${proposal.id}/actions`, { action, comment }));
    // Once a lecturer has decided, the proposal leaves their stage and is no longer visible to them.
    if (lecturer) navigate("/", { replace: true });
  };

  const reviseWithAgent = () =>
    run(() => api.post<ScheduleProposal>(`/api/proposals/${proposal.id}/revise-with-agent`)).catch(() => undefined);

  const runExport = async (kind: "pdf" | "docx") => {
    setExporting(kind);
    setError("");
    try {
      await api.download(`/api/proposals/${proposal.id}/export?format=${kind}`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setExporting("");
    }
  };

  const pickWeek = (id: string) => {
    setExpandedWeek(id);
    document.getElementById(`week-${id}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <PageHero
        eyebrow="PROPOSED SYLLABUS"
        title={`${doc.courseCode} · ${doc.courseName}`}
        subtitle={`${proposal.summary}${proposal.analysis.proposalMethod === "llm" ? " (Drafted by the AI agent; checked by the constraint validator.)" : ""}`}
        stats={[
          { value: changedCount, label: "CHANGED WEEKS" },
          { value: `${peakBefore}h`, label: "PEAK BEFORE" },
          { value: `${peakAfter}h`, label: "PEAK AFTER" },
          { value: doc.intake, label: "INTAKE" },
        ]}
        aside={
          <div className="flex flex-col items-end gap-2">
            {inquiry && <InquiryStatusBadge status={inquiry.status} size="lg" />}
            <span className="rounded-full bg-white/10 px-3 py-1 text-xs font-semibold text-amber-200 ring-1 ring-inset ring-white/20">
              {PROPOSAL_STATUS_LABELS[proposal.status]}
            </span>
          </div>
        }
      />

      <ApprovalWorkflowPanel proposal={proposal} busy={busy} onAction={onAction} />
      <FeedbackSummaryPanel
        analysis={proposal.analysis}
        baselineText={inquiry ? `${inquiry.threshold.baseline}/5 or heavier` : "as heavy"}
      />
      <WorkloadChart weeks={doc.weeks} onPickWeek={pickWeek} />

      {proposal.warnings.length > 0 && (
        <div className="card border-amber-200 bg-amber-50 px-5 py-4 text-sm text-amber-800">
          <p className="flex items-center gap-2 font-semibold">
            <TriangleAlert className="size-4" /> Constraint check
          </p>
          <ul className="mt-1 list-disc pl-6">
            {proposal.warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </div>
      )}

      <SyllabusDocumentEditor
        document={doc}
        editing={editing}
        view={view}
        onViewChange={setView}
        expandedWeek={expandedWeek}
        onExpand={setExpandedWeek}
        onChange={(patch) => setDraft((d) => (d ? { ...d, ...patch } : d))}
      />

      {error && <p className="card border-rose-200 bg-rose-50 px-5 py-3 text-sm text-rose-700">{error}</p>}

      <div className="flex flex-wrap items-center justify-end gap-3 pb-12">
        {editing ? (
          <>
            <button onClick={() => { setEditing(false); setDraft(null); }} className="btn-ghost">
              <X className="size-4" /> Cancel
            </button>
            <button onClick={save} disabled={busy} className="btn-primary">
              <Check className="size-4" /> Save changes
            </button>
          </>
        ) : (
          <>
            {!proposal.approved && (
              <span className="mr-auto text-xs text-slate-500">Exports before final approval are marked DRAFT.</span>
            )}
            <button
              onClick={() => {
                setDraft(structuredClone(proposal.document));
                setView("proposed");
                setEditing(true);
              }}
              disabled={!proposal.canEdit}
              title={proposal.canEdit ? "Edit the proposal" : "Editing is locked while the proposal is under review (admins can edit before submission or after a revision request)."}
              className="btn-ghost disabled:cursor-not-allowed disabled:opacity-50"
            >
              {proposal.canEdit ? <Pencil className="size-4" /> : <Lock className="size-4" />} Edit
            </button>
            {proposal.canEdit && proposal.agentAvailable && proposal.triggered && (
              <button
                onClick={reviseWithAgent}
                disabled={busy}
                className="btn-ghost"
                title={proposal.status === "REVISION_REQUESTED" ? "The agent redrafts the schedule using the reviewers' comments" : "The agent redrafts the schedule"}
              >
                <Sparkles className="size-4" /> {busy ? "Agent working..." : "Revise with agent"}
              </button>
            )}
            <ExportMenu exporting={exporting} onPick={runExport} originalKind={proposal.sourceKind} />
          </>
        )}
      </div>
    </div>
  );
}

function ExportMenu({ exporting, onPick, originalKind }: { exporting: string; onPick: (k: "pdf" | "docx") => void; originalKind: string | null }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const close = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);
  const pick = (k: "pdf" | "docx") => {
    setOpen(false);
    onPick(k);
  };
  return (
    <div ref={ref} className="relative">
      <button onClick={() => setOpen(!open)} disabled={!!exporting} className="btn-primary">
        <Download className="size-4" /> {exporting ? `Exporting ${exporting.toUpperCase()}...` : "Export"}
        <ChevronDown className="size-4" />
      </button>
      {open && (
        <div className="card absolute bottom-full right-0 mb-2 w-64 overflow-hidden shadow-xl">
          <button onClick={() => pick("pdf")} className="flex w-full items-center gap-2 px-4 py-3 text-left text-sm hover:bg-slate-50">
            <FileText className="size-4 shrink-0 text-rose-500" /> Export as PDF
          </button>
          <button onClick={() => pick("docx")} className="flex w-full items-start gap-2 border-t border-slate-100 px-4 py-3 text-left text-sm hover:bg-slate-50">
            <FileType2 className="mt-0.5 size-4 shrink-0 text-navy-700" />
            <span>
              Export as DOCX
              <span className="block text-xs text-slate-500">
                {originalKind === "docx" ? "Edits your uploaded original document" : "Uses the standard syllabus template"}
              </span>
            </span>
          </button>
        </div>
      )}
    </div>
  );
}
