import { Link, useLocation } from "react-router-dom";
import { conversationsApi, humanMessage } from "../../api";
import { useCandidateAuth } from "../../auth/CandidateAuth";
import { useAsync } from "../../lib/useAsync";
import { formatDate } from "../../lib/format";
import { Alert, Spinner } from "../../components/ui";
import EmailVerificationBanner from "./EmailVerificationBanner";

export default function CandidateDashboard() {
  const { user } = useCandidateAuth();
  const location = useLocation();
  const convs = useAsync(() => conversationsApi.list({ limit: 3 }), []);

  const profileFields = [user.education_level, user.interests?.length ? "x" : null, user.career_goal];
  const filled = profileFields.filter(Boolean).length;

  return (
    <>
      <h1>Bonjour {user.display_name}</h1>
      {location.state?.welcome && <Alert type="success">Bienvenue ! Votre compte a été créé.</Alert>}
      <EmailVerificationBanner />

      <div className="grid-3">
        <section className="card">
          <h2>Mon profil</h2>
          <p>{filled} / 3 informations facultatives renseignées.</p>
          <Link to="/mon-espace/profil" className="btn btn--ghost">Compléter</Link>
        </section>

        <section className="card">
          <h2>Mes conversations</h2>
          {convs.loading && !convs.data && <Spinner />}
          {convs.error && <p className="muted">{humanMessage(convs.error)}</p>}
          {convs.data && convs.data.length === 0 && (
            <p className="muted">Aucune conversation enregistrée. Depuis l'assistant, utilisez « Enregistrer dans mon espace ».</p>
          )}
          {convs.data?.length > 0 && (
            <ul className="plain-list">
              {convs.data.map((c) => (
                <li key={c.id}>
                  <Link to={`/mon-espace/conversations/${c.id}`}>{c.title ?? "Conversation sans titre"}</Link>
                  <small className="muted"> · {formatDate(c.claimed_at ?? c.created_at)}</small>
                </li>
              ))}
            </ul>
          )}
          <Link to="/mon-espace/conversations" className="btn btn--ghost">Tout voir</Link>
        </section>

        <section className="card">
          <h2>Assistant d'orientation</h2>
          <p>Posez vos questions sur les formations de l'IIT et de l'ISB.</p>
          <Link to="/assistant" className="btn btn--primary">Ouvrir l'assistant</Link>
        </section>
      </div>
    </>
  );
}
