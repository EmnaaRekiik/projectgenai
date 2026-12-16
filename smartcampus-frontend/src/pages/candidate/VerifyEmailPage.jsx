import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { candidatesApi, ApiError, humanMessage } from "../../api";
import { useCandidateAuth } from "../../auth/CandidateAuth";
import { Alert, Field } from "../../components/ui";

/**
 * Le backend envoie un JETON BRUT par email (app/auth/verification.py), à transmettre à
 * POST /candidates/verify-email. Cette page permet de le coller, et accepte aussi ?token=…
 * (si l'email est un jour modifié pour contenir un lien). Le jeton est à usage unique.
 */
export default function VerifyEmailPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { isAuthenticated, setUser } = useCandidateAuth();
  const [token, setToken] = useState(params.get("token") ?? "");
  const [state, setState] = useState({ status: "idle", message: null }); // idle | busy | done | error
  const autoSubmitted = useRef(false); // garde : StrictMode exécute les effets 2 fois, le jeton n'est valable qu'une fois

  async function verify(value) {
    const clean = value.trim();
    if (clean.length < 32) {
      setState({ status: "error", message: "Le code est trop court : copiez-le en entier depuis l'email." });
      return;
    }
    setState({ status: "busy", message: null });
    try {
      await candidatesApi.verifyEmail(clean);
      if (isAuthenticated) {
        try { setUser(await candidatesApi.me()); } catch { /* le profil se rafraîchira au prochain chargement */ }
      }
      setState({ status: "done", message: null });
    } catch (err) {
      const invalid = err instanceof ApiError && (err.status === 400 || err.status === 422);
      setState({
        status: "error",
        message: invalid
          ? "Code invalide, expiré (24 h) ou déjà utilisé. Demandez un nouvel email depuis votre espace."
          : humanMessage(err),
      });
    }
  }

  useEffect(() => {
    const fromUrl = params.get("token");
    if (fromUrl && !autoSubmitted.current) {
      autoSubmitted.current = true;
      navigate("/verification", { replace: true }); // retire le secret de l'URL et de l'historique
      verify(fromUrl);
    }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  if (state.status === "done") {
    return (
      <div className="container container--narrow center-text">
        <h1>Adresse email vérifiée ✅</h1>
        <p>Merci, votre adresse email est maintenant confirmée.</p>
        <Link to={isAuthenticated ? "/mon-espace" : "/connexion"} className="btn btn--primary">
          {isAuthenticated ? "Aller à mon espace" : "Se connecter"}
        </Link>
      </div>
    );
  }

  return (
    <div className="container container--narrow">
      <div className="card auth-card">
        <h1>Vérifier mon adresse email</h1>
        <p className="muted">Collez ci-dessous le code reçu par email (valable 24 heures, utilisable une seule fois).</p>
        <form onSubmit={(e) => { e.preventDefault(); verify(token); }} noValidate>
          <Alert type="error">{state.message}</Alert>
          <Field label="Code de vérification" value={token} onChange={(e) => setToken(e.target.value)} autoComplete="off" spellCheck="false" />
          <button className="btn btn--primary btn--block" disabled={state.status === "busy" || !token.trim()}>
            {state.status === "busy" ? "Vérification…" : "Confirmer"}
          </button>
        </form>
        <p className="auth-card__foot muted">
          Pas reçu d'email ? Connectez-vous puis demandez un nouvel envoi depuis <Link to="/mon-espace">votre espace</Link>.
        </p>
      </div>
    </div>
  );
}
