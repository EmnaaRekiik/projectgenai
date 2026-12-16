import { useState } from "react";
import { Link } from "react-router-dom";
import { candidatesApi, ApiError, humanMessage } from "../../api";
import { useCandidateAuth } from "../../auth/CandidateAuth";
import { Alert } from "../../components/ui";

export default function EmailVerificationBanner() {
  const { user, setUser } = useCandidateAuth();
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null); // { type, text }

  if (user.email_verified_at) return null;

  async function resend() {
    setBusy(true);
    setResult(null);
    try {
      const res = await candidatesApi.resendVerification();
      if (res?.detail === "Email already verified") {
        setUser(await candidatesApi.me());
        return;
      }
      // 202 : le serveur ne garantit pas la livraison ("If delivery succeeds…").
      setResult({ type: "success", text: `Si l'envoi d'emails est actif sur le serveur, un nouveau code a été envoyé à ${user.email}.` });
    } catch (err) {
      setResult({
        type: "error",
        text: err instanceof ApiError && err.status === 503
          ? "L'envoi d'emails n'est pas disponible sur ce serveur pour le moment."
          : humanMessage(err), // 429 : 3 envois par heure au maximum
      });
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Alert type="warning">
        Votre adresse email n'est pas vérifiée.{" "}
        <button className="link-btn" onClick={resend} disabled={busy}>{busy ? "Envoi…" : "Renvoyer l'email"}</button>
        {" · "}
        <Link to="/verification">J'ai un code</Link>
      </Alert>
      {result && <Alert type={result.type}>{result.text}</Alert>}
    </>
  );
}
