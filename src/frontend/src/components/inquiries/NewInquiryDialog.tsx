import { useState } from "react";
import { Link } from "react-router-dom";
import { Upload, X } from "lucide-react";
import type { CourseSummary, Group, Inquiry } from "../../types/domain";
import { api } from "../../api/apiClient";
import { INTAKES } from "../../utils/intakes";

interface Props {
  courses: CourseSummary[];
  existing: Inquiry[];
  onClose: () => void;
  onCreated: (created: Inquiry[]) => void;
}

/** Dialog that creates one planned inquiry per selected course for the chosen intake. */
export default function NewInquiryDialog({ courses, existing, onClose, onCreated }: Props) {
  const [intake, setIntake] = useState(INTAKES[0]);
  const [codes, setCodes] = useState<string[]>([]);
  const [audiences, setAudiences] = useState<Group[]>(["student", "lecturer"]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const openFor = (code: string) => existing.some((i) => i.courseCode === code && i.intake === intake && i.status !== "closed");
  const toggle = <T,>(list: T[], v: T) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);

  const submit = async () => {
    if (!codes.length || !audiences.length) return;
    setBusy(true);
    setError("");
    try {
      onCreated(await api.post<Inquiry[]>("/api/inquiries", { courseCodes: codes, intake, audiences }));
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-40 grid place-items-center bg-slate-900/40 p-4 animate-fade-in" onClick={onClose}>
      <div className="card w-full max-w-2xl shadow-2xl" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
          <h2 className="text-lg font-semibold">New Inquiry</h2>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-700" aria-label="Close">
            <X className="size-5" />
          </button>
        </div>

        <div className="space-y-6 px-6 py-5">
          <div>
            <label className="text-sm font-medium">Intake</label>
            <select value={intake} onChange={(e) => setIntake(e.target.value)} className="field mt-2">
              {INTAKES.map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
          </div>

          <div>
            <div className="flex items-baseline justify-between">
              <label className="text-sm font-medium">Courses</label>
              <button
                type="button"
                className="text-xs font-medium text-navy-700 hover:underline"
                onClick={() => setCodes(codes.length === courses.length ? [] : courses.map((c) => c.code))}
              >
                {codes.length === courses.length ? "Clear all" : "Select all"}
              </button>
            </div>
            <p className="mt-1 text-xs text-slate-500">
              One inquiry is created for each selected course. Missing a course?{" "}
              <Link to="/assessments/upload" className="inline-flex items-center gap-1 font-medium text-navy-700 hover:underline">
                <Upload className="size-3" /> Upload its syllabus
              </Link>
            </p>
            <div className="mt-3 max-h-64 divide-y divide-slate-100 overflow-auto rounded-xl border border-slate-200">
              {courses.map((c) => (
                <label key={c.code} className="flex cursor-pointer items-center gap-3 px-4 py-3 hover:bg-slate-50">
                  <input type="checkbox" checked={codes.includes(c.code)} onChange={() => setCodes(toggle(codes, c.code))} className="size-4 accent-navy-900" />
                  <code className="w-20 text-xs font-semibold">{c.code}</code>
                  <span className="flex-1 text-sm">{c.name}</span>
                  {openFor(c.code) && (
                    <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-700">already has an open inquiry</span>
                  )}
                </label>
              ))}
            </div>
          </div>

          <div>
            <label className="text-sm font-medium">Survey audience</label>
            <p className="mt-1 text-xs text-slate-500">Each group gets its own question set and anonymous link.</p>
            <div className="mt-3 flex gap-3">
              {(["student", "lecturer"] as Group[]).map((g) => (
                <label
                  key={g}
                  className={`flex cursor-pointer items-center gap-2 rounded-xl border px-4 py-2.5 text-sm ${
                    audiences.includes(g) ? "border-navy-900 bg-navy-900 text-white" : "border-slate-200"
                  }`}
                >
                  <input type="checkbox" className="sr-only" checked={audiences.includes(g)} onChange={() => setAudiences(toggle(audiences, g))} />
                  {g === "student" ? "Students" : "Lecturers"}
                </label>
              ))}
            </div>
          </div>
          {error && <p className="text-sm text-rose-600">{error}</p>}
        </div>

        <div className="flex items-center justify-between border-t border-slate-200 px-6 py-4">
          <p className="text-xs text-slate-500">Next: review and approve the survey questions, then set the deadline.</p>
          <div className="flex gap-2">
            <button onClick={onClose} className="btn-ghost">Cancel</button>
            <button onClick={submit} disabled={busy || !codes.length || !audiences.length} className="btn-primary">
              {busy ? "Drafting questions..." : `Create ${codes.length > 1 ? `${codes.length} inquiries` : "inquiry"}`}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
