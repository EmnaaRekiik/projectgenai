import { useState } from "react";
import { Alert, Field } from "../components/ui";
import { ApiError, humanMessage } from "../api";

// Formulaire de connexion partagé (candidat et staff).
export default function LoginForm({ onSubmit, submitLabel = "Se connecter", sessionExpired, notice }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  async function handle(event) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await onSubmit({ email: email.trim(), password });
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        // Le backend renvoie le MÊME 401 pour un mauvais mot de passe et pour un compte verrouillé.
        setError("Email ou mot de passe incorrect. Après 5 échecs, le compte est verrouillé 15 minutes.");
      } else {
        setError(humanMessage(err));
      }
      setBusy(false);
    }
  }

  return (
    <form onSubmit={handle} noValidate>
      {notice && !error && <Alert type="success">{notice}</Alert>}
      {sessionExpired && !error && !notice && (
        <Alert type="warning">Votre session a expiré. Veuillez vous reconnecter.</Alert>
      )}
      <Alert type="error">{error}</Alert>
      <Field
        label="Adresse email"
        type="email"
        autoComplete="email"
        required
        value={email}
        onChange={(e) => setEmail(e.target.value)}
      />
      <Field
        label="Mot de passe"
        type="password"
        autoComplete="current-password"
        required
        value={password}
        onChange={(e) => setPassword(e.target.value)}
      />
      <button className="btn btn--primary btn--block" disabled={busy || !email || !password}>
        {busy ? "Connexion…" : submitLabel}
      </button>
    </form>
  );
}
