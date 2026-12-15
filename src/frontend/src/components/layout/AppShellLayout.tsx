import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { BookOpenText, ClipboardList, FileCheck2, GraduationCap, Inbox, LogOut, Menu, MessageSquareText, X } from "lucide-react";
import { isLecturer, ROLE_LABELS, signOut, useSession } from "../../state/sessionStore";

const SHARED_PLANS = { to: "/shared-plans", label: "Shared Plans", icon: Inbox, match: (p: string) => p.startsWith("/shared-plans") || p.startsWith("/syllabus") };
const STAFF_NAV = [
  { to: "/", label: "Course Inquiries", icon: ClipboardList, match: (p: string) => p === "/" },
  { to: "/assessments", label: "Course Assessments", icon: BookOpenText, match: (p: string) => p.startsWith("/assessments") },
  SHARED_PLANS,
];
/** Lecturers only answer open surveys and review proposals at their stage: no inquiry pages. */
const LECTURER_NAV = [
  { to: "/", label: "My Surveys", icon: MessageSquareText, match: (p: string) => p === "/" },
  { to: "/reviews", label: "Plan Review", icon: FileCheck2, match: (p: string) => p.startsWith("/reviews") },
  SHARED_PLANS,
];

function breadcrumb(pathname: string, lecturer: boolean): { label: string; to?: string }[] {
  const home = lecturer ? "My Surveys" : "Course Inquiries";
  if (pathname.startsWith("/shared-plans/")) return [{ label: "Shared Plans", to: "/shared-plans" }, { label: "Sent Review" }];
  if (pathname === "/shared-plans") return [{ label: "Shared Plans" }];
  if (pathname.startsWith("/reviews")) return [{ label: home, to: "/" }, { label: "Plan Review" }];
  if (pathname.startsWith("/syllabus")) return [{ label: "Shared Plans", to: "/shared-plans" }, { label: "Proposed Syllabus" }];
  if (lecturer) return [{ label: home }];
  if (pathname === "/assessments/upload") return [{ label: "Course Assessments", to: "/assessments" }, { label: "Upload Proposed Syllabus" }];
  if (pathname.startsWith("/assessments/")) return [{ label: "Course Assessments", to: "/assessments" }, { label: pathname.split("/")[2] }];
  if (pathname === "/assessments") return [{ label: "Course Assessments" }];
  return [{ label: "Course Inquiries" }];
}

/** Navy sidebar + breadcrumb header wrapping every signed-in page. */
export default function AppShellLayout() {
  const session = useSession();
  const { pathname } = useLocation();
  const lecturer = isLecturer(session?.user.role);
  const nav = lecturer ? LECTURER_NAV : STAFF_NAV;
  const [menuOpen, setMenuOpen] = useState(false); // small screens only
  useEffect(() => setMenuOpen(false), [pathname]);

  return (
    <div className="flex min-h-screen">
      {menuOpen && <div className="fixed inset-0 z-30 bg-slate-900/40 lg:hidden" onClick={() => setMenuOpen(false)} />}
      <aside
        id="main-menu"
        className={`fixed inset-y-0 left-0 z-30 w-64 flex-col bg-navy-950 px-4 py-5 text-white lg:flex ${menuOpen ? "flex" : "hidden"}`}
      >
        <BrandMark />

        <p className="mt-7 px-3 text-[11px] font-semibold tracking-widest text-white/50">MAIN</p>
        <nav className="mt-2 space-y-1">
          {nav.map(({ to, label, icon: Icon, match }) => (
            <NavLink
              key={to}
              to={to}
              className={`flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition ${
                match(pathname) ? "border border-white/15 bg-navy-800 font-medium" : "text-white/75 hover:bg-white/5"
              }`}
            >
              <Icon className="size-4" /> {label}
            </NavLink>
          ))}
        </nav>

        <div className="mt-auto border-t border-white/10 px-2 pt-4">
          <p className="truncate text-sm font-medium">{session?.user.name}</p>
          <p className="truncate text-xs text-white/60">{session?.user.email}</p>
          {session && (
            <span className="mt-2 inline-block rounded-full bg-white/10 px-2.5 py-0.5 text-[11px] font-semibold text-rose-200 ring-1 ring-inset ring-white/15">
              {ROLE_LABELS[session.user.role]}
            </span>
          )}
          <button onClick={signOut} className="mt-3 flex items-center gap-2 text-sm text-white/75 hover:text-white">
            <LogOut className="size-4" /> Sign out
          </button>
        </div>
      </aside>

      <div className="min-w-0 flex-1 lg:ml-64">
        <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/90 px-4 py-4 text-sm backdrop-blur lg:px-8">
          <button
            onClick={() => setMenuOpen(!menuOpen)}
            aria-label="Menu"
            aria-expanded={menuOpen}
            aria-controls="main-menu"
            className="mr-3 inline-grid size-8 place-items-center rounded-lg border border-slate-200 align-middle lg:hidden"
          >
            {menuOpen ? <X className="size-4" /> : <Menu className="size-4" />}
          </button>
          <span className="text-slate-500">MomosaAI</span>
          {breadcrumb(pathname, lecturer).map((c) => (
            <span key={c.label}>
              <span className="mx-2 text-slate-300">/</span>
              {c.to ? (
                <Link to={c.to} className="text-slate-500 hover:text-slate-900">{c.label}</Link>
              ) : (
                <span className="font-medium">{c.label}</span>
              )}
            </span>
          ))}
        </header>
        <main className="px-4 py-6 lg:px-8 lg:py-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}

export function BrandMark({ light = true }: { light?: boolean }) {
  return (
    <div className={`flex items-center gap-3 px-2 pb-5 ${light ? "border-b border-white/10" : ""}`}>
      <div
        className={`grid size-10 place-items-center rounded-full border ${
          light ? "border-white/30 bg-white/10 text-white" : "border-navy-900/20 bg-navy-900 text-white"
        }`}
      >
        <GraduationCap className="size-5" />
      </div>
      <div>
        <p className={`text-[15px] font-bold leading-tight ${light ? "text-white" : "text-navy-900"}`}>MomosaAI</p>
        <p className={`text-xs ${light ? "text-white/60" : "text-slate-500"}`}>Workload Portal</p>
      </div>
    </div>
  );
}
