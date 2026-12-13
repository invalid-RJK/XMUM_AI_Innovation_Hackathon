import { Navigate, Route, Routes, useSearchParams } from "react-router-dom";
import { isLecturer, useSession } from "./state/sessionStore";
import SignInPage, { safeNext } from "./pages/SignInPage";
import InquiryDashboardPage from "./pages/InquiryDashboardPage";
import SyllabusProposalPage from "./pages/SyllabusProposalPage";
import CourseSyllabiPage from "./pages/CourseSyllabiPage";
import SyllabusUploadPage from "./pages/SyllabusUploadPage";
import PublicSurveyPage from "./pages/PublicSurveyPage";
import OpenSurveysPage from "./pages/OpenSurveysPage";
import LecturerHomePage from "./pages/LecturerHomePage";
import AppShellLayout from "./components/layout/AppShellLayout";

/**
 * Public:    /surveys (open student surveys), /s/:token (one survey), /login
 * Lecturer:  / (open lecturer surveys + proposals awaiting lecturer review), /syllabus/:inquiryId
 * Admin, head of department, registrar: /, /courses, /courses/upload, /syllabus/:inquiryId
 * (Creating/launching inquiries and uploading syllabi is admin-only; the backend enforces every rule.)
 */
export default function AppRouter() {
  const session = useSession();
  const role = session?.user.role;

  return (
    <Routes>
      <Route path="/s/:token" element={<PublicSurveyPage />} />
      <Route path="/surveys" element={<OpenSurveysPage />} />
      {session ? (
        <>
          <Route element={<AppShellLayout />}>
            {isLecturer(role) ? (
              <Route path="/" element={<LecturerHomePage />} />
            ) : (
              <>
                <Route path="/" element={<InquiryDashboardPage />} />
                <Route path="/courses" element={<CourseSyllabiPage />} />
                {role === "admin" && <Route path="/courses/upload" element={<SyllabusUploadPage />} />}
              </>
            )}
            <Route path="/syllabus/:inquiryId" element={<SyllabusProposalPage />} />
          </Route>
          <Route path="/login" element={<AfterSignIn />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </>
      ) : (
        <>
          <Route path="/login" element={<SignInPage />} />
          <Route path="*" element={<Navigate to="/login" replace />} />
        </>
      )}
    </Routes>
  );
}

/** Signed in on /login?next=...: continue to `next` (e.g. the lecturer survey that asked for sign-in). */
function AfterSignIn() {
  const [params] = useSearchParams();
  return <Navigate to={safeNext(params.get("next"))} replace />;
}
