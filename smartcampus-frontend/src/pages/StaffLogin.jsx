import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { useStaffAuth } from "../auth/StaffAuth";
import LoginForm from "./LoginForm";

export default function StaffLogin() {
  const { login, isAuthenticated, sessionExpired } = useStaffAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const redirectTo = location.state?.from?.pathname || "/admin";

  if (isAuthenticated) return <Navigate to={redirectTo} replace />;

  return (
    <div className="center-screen">
      <div className="card auth-card">
        <h1>Espace personnel</h1>
        <p className="muted">Réservé au personnel IIT / ISB.</p>
        <LoginForm
          submitLabel="Accéder au back-office"
          sessionExpired={sessionExpired}
          onSubmit={async (credentials) => {
            await login(credentials);
            navigate(redirectTo, { replace: true });
          }}
        />
        <p className="auth-card__foot"><Link to="/">← Retour au site public</Link></p>
      </div>
    </div>
  );
}
