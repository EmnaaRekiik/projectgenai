import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { candidatesApi, ApiError, humanMessage } from "../../api";
import { useCandidateAuth } from "../../auth/CandidateAuth";
import { LIMITS } from "../../config";
import { Alert, Field } from "../../components/ui";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

// Validation côté client : mêmes bornes que le backend (CandidateRegister), messages en français.
export function validateRegister({ email, display_name, password, confirm }) {
  const errors = {};
  if (!EMAIL_RE.test(email.trim())) errors.email = "Adresse email invalide.";
  const name = display_name.trim();
  if (name.length < LIMITS.displayNameMin) errors.display_name = `Au moins ${LIMITS.displayNameMin} caractères.`;
  else if (name.length > LIMITS.displayNameMax) errors.display_name = `Au plus ${LIMITS.displayNameMax} caractères.`;
  if (password.length < LIMITS.passwordMinChars) errors.password = `Au moins ${LIMITS.passwordMinChars} caractères.`;
  else if (password.length > 128) errors.password = "Au plus 128 caractères.";
  if (!errors.password && confirm !== password) errors.confirm = "Les mots de passe ne correspondent pas.";
  return errors;
}

export default function RegisterPage() {
  const { login, isAuthenticated } = useCandidateAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ email: "", display_name: "", password: "", confirm: "" });
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState(null);
  const [busy, setBusy] = useState(false);

  if (isAuthenticated) return <Navigate to="/mon-espace" replace />;

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));

  async function submit(event) {
    event.preventDefault();
    const found = validateRegister(form);
    setErrors(found);
    setFormError(null);
    if (Object.keys(found).length) return;

    setBusy(true);
    const email = form.email.trim();
    try {
      await candidatesApi.register({ email, display_name: form.display_name.trim(), password: form.password });
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setErrors({ email: "Un compte existe déjà avec cette adresse email." });
      } else if (err instanceof ApiError && err.fieldErrors) {
        setErrors(err.fieldErrors);
      } else {
        setFormError(humanMessage(err));
      }
      setBusy(false);
      return;
    }
    // register renvoie le profil, PAS de jeton : on se connecte avec les mêmes identifiants.
    try {
      await login({ email, password: form.password });
      navigate("/mon-espace", { replace: true, state: { welcome: true } });
    } catch {
      navigate("/connexion", { replace: true, state: { registered: true } });
    }
  }

  return (
    <div className="container container--narrow">
      <div className="card auth-card">
        <h1>Créer un compte candidat</h1>
        <p className="muted">
          Un compte n'est pas nécessaire pour discuter avec l'assistant. Il sert à conserver vos
          conversations et à compléter votre profil.
        </p>
        <form onSubmit={submit} noValidate>
          <Alert type="error">{formError}</Alert>
          <Field label="Nom affiché" autoComplete="name" value={form.display_name} onChange={set("display_name")} error={errors.display_name} />
          <Field
            label="Adresse email"
            type="email"
            autoComplete="email"
            value={form.email}
            onChange={set("email")}
            error={errors.email}
          />
          {errors.email?.includes("existe déjà") && (
            <p className="muted" style={{ marginTop: -8 }}><Link to="/connexion">Se connecter à ce compte</Link></p>
          )}
          <Field
            label="Mot de passe"
            type="password"
            autoComplete="new-password"
            value={form.password}
            onChange={set("password")}
            error={errors.password}
            hint={`${form.password.length} / ${LIMITS.passwordMinChars} caractères minimum`}
          />
          <Field label="Confirmer le mot de passe" type="password" autoComplete="new-password" value={form.confirm} onChange={set("confirm")} error={errors.confirm} />
          <button className="btn btn--primary btn--block" disabled={busy}>{busy ? "Création…" : "Créer mon compte"}</button>
        </form>
        <p className="auth-card__foot">Déjà inscrit ? <Link to="/connexion">Se connecter</Link></p>
      </div>
    </div>
  );
}
