import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useCandidateAuth } from "./CandidateAuth";
import { useStaffAuth } from "./StaffAuth";
import { PageLoader } from "../components/ui";
import Forbidden from "../pages/Forbidden";

/** Protège les routes réservées aux candidats connectés. */
export function RequireCandidate() {
  const { isAuthenticated, ready } = useCandidateAuth();
  const location = useLocation();
  if (!ready) return <PageLoader />;
  if (!isAuthenticated) {
    // `from` permet de revenir sur la page demandée après connexion.
    return <Navigate to="/connexion" replace state={{ from: location }} />;
  }
  return <Outlet />;
}

/**
 * Protège les routes staff. `allow` (optionnel) : liste de rôles autorisés.
 * Connecté mais rôle insuffisant -> page 403 (et non redirection : l'utilisateur comprend pourquoi).
 */
export function RequireStaff({ allow }) {
  const { isAuthenticated, ready, user } = useStaffAuth();
  const location = useLocation();
  if (!ready) return <PageLoader />;
  if (!isAuthenticated) {
    return <Navigate to="/admin/connexion" replace state={{ from: location }} />;
  }
  if (allow && !allow.includes(user.role)) return <Forbidden />;
  return <Outlet />;
}
