import { BrowserRouter, Routes, Route } from "react-router-dom";
import { CandidateAuthProvider } from "./auth/CandidateAuth";
import { StaffAuthProvider } from "./auth/StaffAuth";
import { RequireCandidate, RequireStaff } from "./auth/guards";
import { CATALOGUE_READERS, STAFF_MANAGERS } from "./lib/permissions";

import PublicLayout from "./layouts/PublicLayout";
import StaffLayout from "./layouts/StaffLayout";
import Home from "./pages/Home";
import CandidateLogin from "./pages/CandidateLogin";
import CandidateSpaceLayout from "./pages/candidate/CandidateSpaceLayout";
import CandidateDashboard from "./pages/candidate/CandidateDashboard";
import ProfilePage from "./pages/candidate/ProfilePage";
import SecurityPage from "./pages/candidate/SecurityPage";
import ConversationsPage from "./pages/candidate/ConversationsPage";
import ConversationDetailPage from "./pages/candidate/ConversationDetailPage";
import RegisterPage from "./pages/candidate/RegisterPage";
import VerifyEmailPage from "./pages/candidate/VerifyEmailPage";
import StaffLogin from "./pages/StaffLogin";
import StaffDashboard from "./pages/StaffDashboard";
import { Documents, Ingestion, Staff } from "./pages/admin/Admin";
import ConnectionCheck from "./pages/ConnectionCheck";
import Formations from "./pages/admin/Formations";
import ChatPage from "./pages/chat/ChatPage";
import CatalogPage from "./pages/catalogue/CatalogPage";
import ProgramDetailPage from "./pages/catalogue/ProgramDetailPage";
import NotFound from "./pages/NotFound";

export default function App() {
  return (
    <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <CandidateAuthProvider>
        <StaffAuthProvider>
          <Routes>
            {/* ----- Site public ----- */}
            <Route element={<PublicLayout />}>
              <Route index element={<Home />} />
              <Route path="formations" element={<CatalogPage />} />
              <Route path="formations/:programId" element={<ProgramDetailPage />} />
              <Route path="assistant" element={<ChatPage />} />
              <Route path="connexion" element={<CandidateLogin />} />
              <Route path="inscription" element={<RegisterPage />} />
              <Route path="verification" element={<VerifyEmailPage />} />
              <Route path="diagnostic" element={<ConnectionCheck />} />

              {/* Réservé aux candidats connectés */}
              <Route element={<RequireCandidate />}>
                <Route path="mon-espace" element={<CandidateSpaceLayout />}>
                  <Route index element={<CandidateDashboard />} />
                  <Route path="profil" element={<ProfilePage />} />
                  <Route path="securite" element={<SecurityPage />} />
                  <Route path="conversations" element={<ConversationsPage />} />
                  <Route path="conversations/:conversationId" element={<ConversationDetailPage />} />
                </Route>
              </Route>
            </Route>

            {/* ----- Back-office staff ----- */}
            <Route path="admin/connexion" element={<StaffLogin />} />
            <Route path="admin" element={<RequireStaff />}>
              <Route element={<StaffLayout />}>
                <Route index element={<StaffDashboard />} />
                <Route element={<RequireStaff allow={CATALOGUE_READERS} />}>
                  <Route path="formations" element={<Formations />} />
                  <Route path="documents" element={<Documents />} />
                  <Route path="ingestion" element={<Ingestion />} />
                </Route>
                <Route element={<RequireStaff allow={STAFF_MANAGERS} />}>
                  <Route path="comptes" element={<Staff />} />
                </Route>
              </Route>
            </Route>

            <Route path="*" element={<NotFound />} />
          </Routes>
        </StaffAuthProvider>
      </CandidateAuthProvider>
    </BrowserRouter>
  );
}
