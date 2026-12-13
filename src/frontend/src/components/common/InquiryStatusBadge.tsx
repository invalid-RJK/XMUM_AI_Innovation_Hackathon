import { CalendarClock, Lock, Radio, type LucideIcon } from "lucide-react";
import type { InquiryStatus } from "../../types/domain";

interface StatusStyle {
  label: string;
  icon: LucideIcon;
  badge: string;
  dot: string;
  /** Left accent stripe on inquiry cards. */
  stripe: string;
  description: string;
}

/** Single source of truth for how each inquiry status looks everywhere. */
export const STATUS_STYLES: Record<InquiryStatus, StatusStyle> = {
  planned: {
    label: "Planned",
    icon: CalendarClock,
    badge: "bg-sky-50 text-sky-700 ring-sky-200",
    dot: "bg-sky-500",
    stripe: "bg-sky-500",
    description: "Waiting for a deadline to launch",
  },
  ongoing: {
    label: "Ongoing",
    icon: Radio,
    badge: "bg-emerald-50 text-emerald-700 ring-emerald-200",
    dot: "bg-emerald-500",
    stripe: "bg-emerald-500",
    description: "Collecting responses",
  },
  closed: {
    label: "Closed",
    icon: Lock,
    badge: "bg-slate-100 text-slate-600 ring-slate-300",
    dot: "bg-slate-400",
    stripe: "bg-slate-400",
    description: "Deadline reached, syllabus proposed",
  },
};

export default function InquiryStatusBadge({ status, size = "md" }: { status: InquiryStatus; size?: "md" | "lg" }) {
  const s = STATUS_STYLES[status];
  const Icon = s.icon;
  return (
    <span
      title={s.description}
      className={`inline-flex items-center gap-1.5 rounded-full font-semibold ring-1 ring-inset ${s.badge} ${
        size === "lg" ? "px-3.5 py-1.5 text-sm" : "px-3 py-1 text-xs"
      }`}
    >
      {status === "ongoing" ? (
        <span className="relative flex size-2">
          <span className={`absolute inline-flex size-full animate-ping rounded-full opacity-75 ${s.dot}`} />
          <span className={`relative inline-flex size-2 rounded-full ${s.dot}`} />
        </span>
      ) : (
        <Icon className={size === "lg" ? "size-4" : "size-3.5"} />
      )}
      {s.label}
    </span>
  );
}
