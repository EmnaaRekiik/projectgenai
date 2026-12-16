import { useState } from "react";
import { candidatesApi, ApiError, humanMessage } from "../../api";
import { useCandidateAuth } from "../../auth/CandidateAuth";
import { LIMITS } from "../../config";
import { Alert, Field } from "../../components/ui";

function PasswordForm() {
  const { forget } = useCandidateAuth();
  const [form, setForm] = useState({ current: "", next: "", confirm: "" });
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  async function submit(event) {
    event.preventDefault();
    const e = {};
    if (!form.current) e.current = "Saisissez votre mot de passe actuel.";
    if (form.next.length < LIMITS.passwordMinChars) e.next = `Au moins ${LIMITS.passwordMinChars} caractères.`;
    else if (form.next.length > 128) e.next = "Au plus 128 caractères.";
    else if (form.next === form.current) e.next = "Le nouveau mot de passe doit être différent de l'actuel.";
    if (!e.next && form.confirm !== form.next) e.confirm = "Les mots de passe ne correspondent pas.";
    setErrors(e);
    setFormError(null);
    if (Object.keys(e).length) return;

    setBusy(true);
    try {
      await candidatesApi.changePassword({ current_password: form.current, new_password: form.next });
      // Le backend révoque TOUTES les sessions, y compris celle-ci : on termine localement.
      // Fin de session locale : la garde de route redirige vers /connexion, qui lit la raison dans le contexte.
      forget("password-changed");
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) setErrors({ current: "Mot de passe actuel incorrect." });
      else if (err instanceof ApiError && err.fieldErrors) setErrors(err.fieldErrors);
      else setFormError(humanMessage(err));
      setBusy(false);
    }
  }

  return (
    <form className="card form-card" onSubmit={submit} noValidate>
      <h2>Changer le mot de passe</h2>
      <p className="muted">Pour votre sécurité, vous serez déconnecté de tous vos appareils.</p>
      <Alert type="error">{formError}</Alert>
      <Field label="Mot de passe actuel" type="password" autoComplete="current-password" value={form.current} onChange={set("current")} error={errors.current} />
      <Field label="Nouveau mot de passe" type="password" autoComplete="new-password" value={form.next} onChange={set("next")} error={errors.new_password ?? errors.next} hint={`${form.next.length} / ${LIMITS.passwordMinChars} caractères minimum`} />
      <Field label="Confirmer le nouveau mot de passe" type="password" autoComplete="new-password" value={form.confirm} onChange={set("confirm")} error={errors.confirm} />
      <button className="btn btn--primary" disabled={busy}>{busy ? "Modification…" : "Changer le mot de passe"}</button>
    </form>
  );
}

function DeleteAccount() {
  const { user, forget } = useCandidateAuth();
  const [typed, setTyped] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const matches = typed.trim().toLowerCase() === user.email.toLowerCase();

  async function remove() {
    setBusy(true);
    setError(null);
    try {
      await candidatesApi.deleteMe();
      forget("deleted");
    } catch (err) {
      setError(humanMessage(err));
      setBusy(false);
    }
  }

  return (
    <section className="card danger-zone">
      <h2>Supprimer mon compte</h2>
      <p>
        Cette action est <strong>définitive</strong> : votre compte, votre profil et toutes vos conversations
        enregistrées sont supprimés.
      </p>
      <Alert type="error">{error}</Alert>
      <Field label={`Pour confirmer, saisissez votre adresse email (${user.email})`} value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" />
      <button className="btn btn--danger" disabled={!matches || busy} onClick={remove}>
        {busy ? "Suppression…" : "Supprimer définitivement mon compte"}
      </button>
    </section>
  );
}

export default function SecurityPage() {
  return (
    <>
      <h1>Sécurité</h1>
      <div className="stack">
        <PasswordForm />
        <DeleteAccount />
      </div>
    </>
  );
}
