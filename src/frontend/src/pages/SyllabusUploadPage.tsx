import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Check, FileUp, TriangleAlert } from "lucide-react";
import type { AssessmentPlan, CourseDetail, CourseDraft, CourseSummary, SyllabusParsePreview } from "../types/domain";
import { api } from "../api/apiClient";
import { useApiResource } from "../hooks/useApiResource";
import { useElapsedSeconds } from "../hooks/useElapsedSeconds";
import PageHero from "../components/common/PageHero";
import CourseDraftForm from "../components/courses/CourseDraftForm";

/** Matches the backend limit (Vercel accepts request bodies up to 4.5 MB). */
const MAX_UPLOAD_BYTES = 4 * 1024 * 1024;

/**
 * Ingest (CLAUDE.md step 1): upload a proposed syllabus -> extracted preview -> human review -> draft its assessments.
 * A course that already exists keeps its original syllabus (surveys and proposals build on it) unless asked otherwise.
 */
export default function SyllabusUploadPage() {
  const navigate = useNavigate();
  const input = useRef<HTMLInputElement>(null);
  const [preview, setPreview] = useState<SyllabusParsePreview | null>(null);
  const [draft, setDraft] = useState<CourseDraft | null>(null);
  const [busy, setBusy] = useState(false);
  const waited = useElapsedSeconds(busy);
  const [error, setError] = useState("");
  const [dragging, setDragging] = useState(false);
  const [replace, setReplace] = useState(false);
  const { data: courses } = useApiResource<CourseSummary[]>("/api/courses");
  const exists = !!draft && !!courses?.some((c) => c.code === draft.code);

  const upload = async (file: File) => {
    if (busy) return;
    if (file.size > MAX_UPLOAD_BYTES) {
      setError("This file is larger than 4 MB. Save a smaller copy (for example without images) and upload that.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const p = await api.upload<SyllabusParsePreview>("/api/syllabi/parse", file);
      setPreview(p);
      setDraft({ ...p.course, uploadId: p.uploadId });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
      if (input.current) input.current.value = ""; // so the same file can be chosen again after an error
    }
  };

  const save = async () => {
    if (!draft || !preview) return;
    setBusy(true);
    setError("");
    try {
      const body = {
        ...draft,
        objectives: draft.objectives.map((x) => x.trim()).filter(Boolean),
        texts: draft.texts.map((x) => x.trim()).filter(Boolean),
      };
      if (!exists || replace) await api.post<CourseDetail>("/api/courses", body);
      await api.post<AssessmentPlan>(`/api/course-assessments/${draft.code}`, { plan: body.plan, dates: preview.dates, filename: preview.filename, uploadId: preview.uploadId });
      navigate(`/assessments/${draft.code}`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <PageHero
        eyebrow="UPLOAD PROPOSED SYLLABUS"
        title={preview ? `Review: ${preview.filename}` : "Draft assessments from a proposed syllabus."}
        subtitle={
          preview
            ? "Check what was extracted, especially the assessments of each week, then draft the questions, answers, criteria and marks."
            : "Upload it as DOCX or PDF, for example a proposed syllabus exported from this portal. You review what was read before anything is saved."
        }
      />

      {!preview && (
        <label
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            const f = e.dataTransfer.files[0];
            if (f) void upload(f);
          }}
          className={`card flex cursor-pointer flex-col items-center justify-center gap-3 border-2 border-dashed px-6 py-20 text-center transition ${
            dragging ? "border-navy-700 bg-slate-50" : ""
          }`}
        >
          <div className="grid size-14 place-items-center rounded-2xl bg-navy-900 text-white">
            <FileUp className="size-6" />
          </div>
          <p className="text-lg font-semibold">{busy ? `Reading syllabus... ${waited} s` : "Drop a syllabus here or click to choose"}</p>
          <p className="text-sm text-slate-500">.docx or .pdf, up to 4 MB</p>
          <input ref={input} type="file" accept=".docx,.pdf" className="sr-only" disabled={busy} onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} />
        </label>
      )}

      {preview && preview.warnings.length > 0 && (
        <div className="card border-amber-200 bg-amber-50 px-5 py-4 text-sm text-amber-800">
          <p className="flex items-center gap-2 font-semibold">
            <TriangleAlert className="size-4" /> Please review ({preview.method} extraction)
          </p>
          <ul className="mt-1 list-disc pl-6">
            {preview.warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </div>
      )}

      {draft && <CourseDraftForm draft={draft} onChange={setDraft} />}

      {exists && (
        <label className="card flex items-start gap-3 px-5 py-4 text-sm">
          <input type="checkbox" checked={replace} onChange={(e) => setReplace(e.target.checked)} className="mt-0.5 size-4 accent-navy-900" />
          <span>
            <b>Also replace the syllabus on file for {draft.code}</b>
            <span className="block text-slate-500">New surveys will use it. Leave this off to draft assessments only; the weekly plan above is used either way.</span>
          </span>
        </label>
      )}

      {error && <p className="card border-rose-200 bg-rose-50 px-5 py-3 text-sm text-rose-700">{error}</p>}

      {draft && (
        <div className="flex justify-end gap-3 pb-12">
          <button
            onClick={() => {
              setPreview(null);
              setDraft(null);
            }}
            disabled={busy}
            className="btn-ghost"
          >
            Upload a different file
          </button>
          <button onClick={save} disabled={busy || !courses} className="btn-primary">
            <Check className="size-4" /> {busy ? `Drafting, usually about a minute... ${waited} s` : "Save and draft assessments"}
          </button>
        </div>
      )}
    </div>
  );
}
