import { useState } from "react";
import { Link } from "react-router-dom";
import { conversationsApi, ApiError, humanMessage } from "../../api";
import { Alert } from "../../components/ui";

// Messages précis pour POST /candidates/me/conversations/claim (voir candidate_conversations.py).
export function describeClaimError(error) {
  if (!(error instanceof ApiError)) return "Une erreur inattendue est survenue.";
  const detail = typeof error.detail === "string" ? error.detail.toLowerCase() : "";
  switch (error.status) {
    case 403: return "Cette conversation anonyme n'appartient pas à cet appareil.";
    case 404: return "Cette conversation anonyme est introuvable (déjà supprimée ?).";
    case 410: return "La session anonyme a expiré : la conversation ne peut plus être enregistrée.";
    case 409:
      if (detail.includes("already attached")) return "Cette conversation est déjà rattachée à un compte.";
      if (detail.includes("empty")) return "La conversation est vide : rien à enregistrer.";
      if (detail.includes("progress")) return "Une réponse est en cours de génération. Réessayez dans un instant.";
      return humanMessage(error);
    default: return humanMessage(error);
  }
}

/**
 * Rattache la conversation visiteur au compte candidat. Le consentement est explicite
 * (case à cocher) car le backend l'exige (consent: Literal[True]). Les messages sont COPIÉS :
 * la session anonyme continue d'exister et d'expirer normalement.
 */
export default function ClaimConversation({ session, disabled }) {
  const [step, setStep] = useState("idle"); // idle | confirm | busy | done
  const [consent, setConsent] = useState(false);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);

  async function claim() {
    setStep("busy");
    setError(null);
    try {
      const out = await conversationsApi.claim(session.id, session.token);
      setResult(out);
      setStep("done");
    } catch (err) {
      setError(describeClaimError(err));
      setStep("confirm");
    }
  }

  if (step === "done") {
    return (
      <Alert type="success">
        {result.already_claimed ? "Cette conversation était déjà enregistrée. " : "Conversation enregistrée dans votre espace. "}
        <Link to={`/mon-espace/conversations/${result.id}`}>La consulter</Link>
      </Alert>
    );
  }

  if (step === "idle") {
    return (
      <button className="btn btn--ghost" disabled={disabled} onClick={() => setStep("confirm")}>
        Enregistrer dans mon espace
      </button>
    );
  }

  return (
    <section className="card claim" aria-label="Enregistrer la conversation">
      <h2>Enregistrer cette conversation</h2>
      <p>Une copie des messages sera conservée dans votre compte jusqu'à ce que vous la supprimiez.</p>
      <Alert type="error">{error}</Alert>
      <label className="check">
        <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
        J'accepte que cette conversation soit conservée dans mon profil.
      </label>
      <div className="claim__actions">
        <button className="btn btn--primary" disabled={!consent || step === "busy"} onClick={claim}>
          {step === "busy" ? "Enregistrement…" : "Enregistrer"}
        </button>
        <button className="btn btn--ghost" disabled={step === "busy"} onClick={() => { setStep("idle"); setError(null); setConsent(false); }}>
          Annuler
        </button>
      </div>
    </section>
  );
}
