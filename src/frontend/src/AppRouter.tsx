import { Navigate, Route, Routes, useParams, useSearchParams } from "react-router-dom";
import { isLecturer, useSession } from "./state/sessionStore";
import SignInPage, { safeNext } from "./pages/SignInPage";
import InquiryDashboardPage from "./pages/InquiryDashboardPage";
import SyllabusProposalPage from "./pages/SyllabusProposalPage";
import CourseAssessmentsPage from "./pages/CourseAssessmentsPage";
import CourseAssessmentDetailPage from "./pages/CourseAssessmentDetailPage";
import SyllabusUploadPage from "./pages/SyllabusUploadPage";
import PublicSurveyPage from "./pages/PublicSurveyPage";
import OpenSurveysPage from "./pages/OpenSurveysPage";
import LecturerHomePage from "./pages/LecturerHomePage";
import PlanReviewPage from "./pages/PlanReviewPage";
import SharedPlansPage from "./pages/SharedPlansPage";
import AppShellLayout from "./components/layout/AppShellLayout";

/**
 * Public:    /surveys (open student surveys), /s/:token (one survey), /login
 * Lecturer:  / (open lecturer surveys + proposals awaiting review), /reviews/:inquiryId (review and send a plan)
 * Any staff: /shared-plans/:planId (reviewed plans sent to or by them)
 * Admin, head of department, registrar: /, /assessments, /assessments/upload, /assessments/:code, /syllabus/:inquiryId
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
              <>
                <Route path="/" element={<LecturerHomePage />} />
                <Route path="/reviews/:inquiryId?" element={<PlanReviewPage />} />
                <Route path="/syllabus/:inquiryId" element={<ToPlanReview />} />
              </>
            ) : (
              <>
                <Route path="/" element={<InquiryDashboardPage />} />
                <Route path="/assessments" element={<CourseAssessmentsPage />} />
                <Route path="/assessments/:code" element={<CourseAssessmentDetailPage />} />
                <Route path="/assessments/upload" element={role === "admin" ? <SyllabusUploadPage /> : <Navigate to="/assessments" replace />} />
                <Route path="/courses/*" element={<Navigate to="/assessments" replace />} />
                <Route path="/syllabus/:inquiryId" element={<SyllabusProposalPage />} />
              </>
            )}
            <Route path="/shared-plans/:planId?" element={<SharedPlansPage />} />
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

/** Lecturers review proposals on their own page; old links keep working. */
function ToPlanReview() {
  return <Navigate to={`/reviews/${useParams().inquiryId}`} replace />;
}

/** Signed in on /login?next=...: continue to `next` (e.g. the lecturer survey that asked for sign-in). */
function AfterSignIn() {
  const [params] = useSearchParams();
  return <Navigate to={safeNext(params.get("next"))} replace />;
}
