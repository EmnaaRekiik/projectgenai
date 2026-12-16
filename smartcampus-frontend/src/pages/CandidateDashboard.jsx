import { useCandidateAuth } from "../auth/CandidateAuth";
import { Alert } from "../components/ui";

// Placeholder de la Partie 2 : prouve la route protégée. Remplacé en Partie 5.
export default function CandidateDashboard() {
  const { user, expiresAt } = useCandidateAuth();
  return (
    <div className="container">
      <h1>Bonjour {user.display_name}</h1>
      {!user.email_verified_at && (
        <Alert type="warning">Votre adresse email n'est pas vérifiée.</Alert>
      )}
      <div className="card">
        <dl className="kv">
          <dt>Email</dt><dd>{user.email}</dd>
          <dt>Session valable jusqu'à</dt><dd>{new Date(expiresAt).toLocaleString("fr-FR")}</dd>
        </dl>
        <p className="muted">Profil complet, conversations et paramètres : Partie 5.</p>
      </div>
    </div>
  );
}
