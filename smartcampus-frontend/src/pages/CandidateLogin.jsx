import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { useCandidateAuth } from "../auth/CandidateAuth";
import LoginForm from "./LoginForm";

export default function CandidateLogin() {
  const { login, isAuthenticated, sessionExpired, endedReason } = useCandidateAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const redirectTo = location.state?.from?.pathname || "/mon-espace";

  if (isAuthenticated) return <Navigate to={redirectTo} replace />;

  return (
    <div className="container container--narrow">
      <div className="card auth-card">
        <h1>Connexion candidat</h1>
        <p className="muted">Accédez à votre profil et à l'historique de vos conversations.</p>
        <LoginForm
          sessionExpired={sessionExpired}
          notice={
            endedReason === "password-changed"
              ? "Mot de passe modifié. Reconnectez-vous avec le nouveau."
              : endedReason === "deleted"
                ? "Votre compte a été supprimé."
                : location.state?.registered
                  ? "Compte créé. Connectez-vous pour continuer."
                  : null
          }
          onSubmit={async (credentials) => {
            await login(credentials);
            navigate(redirectTo, { replace: true });
          }}
        />
        <p className="auth-card__foot">
          Pas encore de compte ? <Link to="/inscription">Créer un compte</Link>
        </p>
      </div>
    </div>
  );
}
