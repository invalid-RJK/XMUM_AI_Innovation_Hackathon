import { useSyncExternalStore } from "react";
import type { StaffRole, StaffUser } from "../types/domain";

/** Signed-in staff session (bearer token from POST /api/auth/login), kept in localStorage. */

interface Session {
  token: string;
  user: StaffUser;
}

const STORAGE_KEY = "lecture-assist.session.v3";
const listeners = new Set<() => void>();

function load(): Session | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as Session) : null;
  } catch {
    return null;
  }
}

let session: Session | null = load();

function set(next: Session | null) {
  session = next;
  if (next) localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  else localStorage.removeItem(STORAGE_KEY);
  listeners.forEach((l) => l());
}

export const getToken = () => session?.token ?? null;
export const signIn = (token: string, user: StaffUser) => set({ token, user });
export const signOut = () => set(null);

export function useSession(): Session | null {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    () => session,
  );
}

export const ROLE_LABELS: Record<StaffRole, string> = {
  admin: "Academic Admin",
  lecturer: "Lecturer",
  dept_head: "Head of Department",
  registrar: "Registrar",
};

/** Only admins create/launch inquiries and upload syllabi (mirrors the backend). */
export const canManageInquiries = (role?: StaffRole) => role === "admin";

/** Lecturers never see inquiries: they answer open surveys and review proposals at their stage. */
export const isLecturer = (role?: StaffRole) => role === "lecturer";
