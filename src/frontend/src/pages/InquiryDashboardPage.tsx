import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Plus, Search } from "lucide-react";
import type { CourseSummary, Inquiry, InquiryStatus } from "../types/domain";
import { api } from "../api/apiClient";
import { useApiResource } from "../hooks/useApiResource";
import { useCurrentTime } from "../hooks/useCurrentTime";
import { canManageInquiries, useSession } from "../state/sessionStore";
import { INTAKES } from "../utils/intakes";
import PageHero from "../components/common/PageHero";
import { STATUS_STYLES } from "../components/common/InquiryStatusBadge";
import InquiryListCard from "../components/inquiries/InquiryListCard";
import NewInquiryDialog from "../components/inquiries/NewInquiryDialog";
import InquiryDetailsPanel from "../components/inquiries/InquiryDetailsPanel";

type StatusTab = "all" | InquiryStatus;
const TABS: StatusTab[] = ["all", "ongoing", "planned", "closed"];
const POLL_MS = 2000;

/** Main page: list, filter and create course inquiries (inquiry-dashboard-template.png). */
export default function InquiryDashboardPage() {
  const navigate = useNavigate();
  const now = useCurrentTime(1000);
  const session = useSession();
  const manage = canManageInquiries(session?.user.role);
  const { data, error, reload, setData } = useApiResource<Inquiry[]>("/api/inquiries", POLL_MS);
  const { data: courses } = useApiResource<CourseSummary[]>("/api/courses");
  const inquiries = useMemo(() => data ?? [], [data]);

  const [query, setQuery] = useState("");
  const [courseFilter, setCourseFilter] = useState("all");
  const [intakeFilter, setIntakeFilter] = useState("all");
  const [sort, setSort] = useState<"latest" | "deadline">("latest");
  const [tab, setTab] = useState<StatusTab>("all");
  const [dialogOpen, setDialogOpen] = useState(false);
  const [detailsId, setDetailsId] = useState<string | null>(null);
  const [actionError, setActionError] = useState("");

  // When an inquiry we saw as ongoing comes back closed (deadline watcher), open its proposed syllabus.
  const lastStatus = useRef<Map<string, InquiryStatus> | null>(null);
  useEffect(() => {
    if (!data) return;
    const previous = lastStatus.current;
    lastStatus.current = new Map(data.map((i) => [i.id, i.status]));
    if (!previous || dialogOpen) return;
    const justClosed = data.find((i) => i.status === "closed" && previous.get(i.id) === "ongoing");
    if (justClosed) navigate(`/syllabus/${justClosed.id}`);
  }, [data, dialogOpen, navigate]);

  const counts = useMemo(() => {
    const c: Record<StatusTab, number> = { all: inquiries.length, ongoing: 0, planned: 0, closed: 0 };
    inquiries.forEach((i) => c[i.status]++);
    return c;
  }, [inquiries]);

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    const list = inquiries.filter((i) => {
      if (tab !== "all" && i.status !== tab) return false;
      if (courseFilter !== "all" && i.courseCode !== courseFilter) return false;
      if (intakeFilter !== "all" && i.intake !== intakeFilter) return false;
      return !q || `${i.courseCode} ${i.courseName} ${i.intake}`.toLowerCase().includes(q);
    });
    const key = (i: Inquiry) =>
      sort === "latest" ? -new Date(i.createdAt).getTime() : i.deadline ? new Date(i.deadline).getTime() : Infinity;
    return [...list].sort((a, b) => key(a) - key(b));
  }, [inquiries, query, courseFilter, intakeFilter, sort, tab]);

  const detailsInquiry = inquiries.find((i) => i.id === detailsId) ?? null;

  const replaceInquiry = (updated: Inquiry | null, id: string) =>
    setData((list) => (list ? (updated ? list.map((i) => (i.id === id ? updated : i)) : list.filter((i) => i.id !== id)) : list));

  const onCreated = (created: Inquiry[]) => {
    setDialogOpen(false);
    setTab("all");
    setData((list) => [...created, ...(list ?? [])]);
    if (created.length === 1) setDetailsId(created[0].id);
  };

  const closeNow = async (id: string) => {
    try {
      await api.post(`/api/inquiries/${id}/close`);
      navigate(`/syllabus/${id}`);
    } catch (e) {
      setActionError((e as Error).message);
      void reload();
    }
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <PageHero
        eyebrow="COURSE INQUIRIES"
        title="Find the overloaded weeks before they find you."
        subtitle="Survey students and lecturers for each course and intake, set a deadline, and get a proposed, rebalanced syllabus when it closes."
        stats={[
          { value: counts.all, label: "TOTAL" },
          { value: counts.ongoing, label: "ONGOING" },
          { value: counts.planned, label: "PLANNED" },
          { value: counts.closed, label: "CLOSED" },
        ]}
        aside={
          manage && (
            <button
              onClick={() => setDialogOpen(true)}
              className="inline-flex items-center gap-2 rounded-xl bg-white px-5 py-3 text-sm font-semibold text-navy-900 shadow-lg hover:bg-slate-100"
            >
              <Plus className="size-4" /> New Inquiry
            </button>
          )
        }
      />

      <section className="card flex flex-wrap gap-3 p-4">
        <div className="relative min-w-64 flex-1">
          <Search className="absolute left-4 top-1/2 size-4 -translate-y-1/2 text-slate-400" />
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search by course code, name or intake..." className="field !pl-11" />
        </div>
        <select value={courseFilter} onChange={(e) => setCourseFilter(e.target.value)} className="field !w-56">
          <option value="all">All courses</option>
          {(courses ?? []).map((c) => (
            <option key={c.code} value={c.code}>
              {c.code} · {c.name}
            </option>
          ))}
        </select>
        <select value={intakeFilter} onChange={(e) => setIntakeFilter(e.target.value)} className="field !w-44">
          <option value="all">All intakes</option>
          {INTAKES.map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
        <select value={sort} onChange={(e) => setSort(e.target.value as typeof sort)} className="field !w-44">
          <option value="latest">Latest first</option>
          <option value="deadline">Deadline soonest</option>
        </select>
      </section>

      <div className="flex flex-wrap gap-2">
        {TABS.map((key) => {
          const active = tab === key;
          return (
            <button
              key={key}
              onClick={() => setTab(key)}
              className={`flex items-center gap-2 rounded-full border px-4 py-2 text-sm font-medium transition ${
                active ? "border-navy-900 bg-navy-900 text-white shadow" : "border-slate-200 bg-white hover:bg-slate-50"
              }`}
            >
              {key !== "all" && <span className={`size-2 rounded-full ${STATUS_STYLES[key].dot}`} />}
              {key === "all" ? "All Inquiries" : STATUS_STYLES[key].label}
              <span className={`rounded-full px-2 text-xs ${active ? "bg-white/20" : "bg-slate-100"}`}>{counts[key]}</span>
            </button>
          );
        })}
      </div>

      {(error || actionError) && <p className="card border-rose-200 bg-rose-50 px-5 py-3 text-sm text-rose-700">{actionError || `Could not reach the server: ${error}`}</p>}

      <section className="space-y-4">
        {!data && !error ? (
          <div className="card px-6 py-16 text-center text-slate-500">Loading inquiries...</div>
        ) : visible.length === 0 ? (
          <div className="card border-dashed px-6 py-16 text-center text-slate-500">No inquiries match these filters.</div>
        ) : (
          visible.map((i) => (
            <InquiryListCard key={i.id} inquiry={i} now={now} onOpenDetails={() => setDetailsId(i.id)} onOpenSyllabus={() => navigate(`/syllabus/${i.id}`)} />
          ))
        )}
      </section>

      {dialogOpen && courses && (
        <NewInquiryDialog courses={courses} existing={inquiries} onClose={() => setDialogOpen(false)} onCreated={onCreated} />
      )}
      {detailsInquiry && detailsInquiry.status !== "closed" && (
        <InquiryDetailsPanel
          key={detailsInquiry.id}
          inquiry={detailsInquiry}
          now={now}
          onClose={() => setDetailsId(null)}
          onChanged={(u) => replaceInquiry(u, detailsInquiry.id)}
          onCloseInquiryNow={() => closeNow(detailsInquiry.id)}
        />
      )}
    </div>
  );
}
