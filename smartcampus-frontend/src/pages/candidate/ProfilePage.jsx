import { useState } from "react";
import { candidatesApi, ApiError, humanMessage } from "../../api";
import { useCandidateAuth } from "../../auth/CandidateAuth";
import { LIMITS } from "../../config";
import { Alert, Field } from "../../components/ui";
import TagInput from "../../components/TagInput";
import EmailVerificationBanner from "./EmailVerificationBanner";

const LEVELS = ["Baccalauréat", "Licence", "Master", "Cycle préparatoire", "Autre"];

// Construit le PATCH avec UNIQUEMENT les champs modifiés. Le backend utilise exclude_unset :
// un champ absent est ignoré ; un champ vide doit être envoyé en null (min_length=2 refuse "").
export function buildProfilePatch(user, draft) {
  const patch = {};
  const name = draft.display_name.trim();
  const edu = draft.education_level.trim() || null;
  const goal = draft.career_goal.trim() || null;
  if (name !== user.display_name) patch.display_name = name;
  if (edu !== (user.education_level ?? null)) patch.education_level = edu;
  if (JSON.stringify(draft.interests) !== JSON.stringify(user.interests ?? [])) patch.interests = draft.interests;
  if (goal !== (user.career_goal ?? null)) patch.career_goal = goal;
  return patch;
}

export default function ProfilePage() {
  const { user, setUser } = useCandidateAuth();
  const [draft, setDraft] = useState({
    display_name: user.display_name,
    education_level: user.education_level ?? "",
    interests: user.interests ?? [],
    career_goal: user.career_goal ?? "",
  });
  const [errors, setErrors] = useState({});
  const [status, setStatus] = useState(null); // { type, text }
  const [busy, setBusy] = useState(false);
  const set = (key) => (e) => setDraft((d) => ({ ...d, [key]: e.target.value }));

  function validate() {
    const e = {};
    const name = draft.display_name.trim();
    if (name.length < LIMITS.displayNameMin || name.length > LIMITS.displayNameMax) e.display_name = `Entre ${LIMITS.displayNameMin} et ${LIMITS.displayNameMax} caractères.`;
    const edu = draft.education_level.trim();
    if (edu && (edu.length < 2 || edu.length > 120)) e.education_level = "Entre 2 et 120 caractères.";
    const goal = draft.career_goal.trim();
    if (goal && (goal.length < 2 || goal.length > 500)) e.career_goal = "Entre 2 et 500 caractères.";
    return e;
  }

  async function save(event) {
    event.preventDefault();
    setStatus(null);
    const found = validate();
    setErrors(found);
    if (Object.keys(found).length) return;
    const patch = buildProfilePatch(user, draft);
    if (Object.keys(patch).length === 0) return setStatus({ type: "info", text: "Aucune modification à enregistrer." });

    setBusy(true);
    try {
      const updated = await candidatesApi.updateMe(patch);
      setUser(updated);
      setDraft({ display_name: updated.display_name, education_level: updated.education_level ?? "", interests: updated.interests ?? [], career_goal: updated.career_goal ?? "" });
      setStatus({ type: "success", text: "Profil enregistré." });
    } catch (err) {
      if (err instanceof ApiError && err.fieldErrors) setErrors(err.fieldErrors);
      setStatus({ type: "error", text: humanMessage(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <h1>Mon profil</h1>
      <EmailVerificationBanner />
      <form className="card form-card" onSubmit={save} noValidate>
        <Alert type={status?.type}>{status?.text}</Alert>
        <Field label="Adresse email" value={user.email} disabled readOnly hint={user.email_verified_at ? "Adresse vérifiée" : "Adresse non vérifiée (non modifiable)"} />
        <Field label="Nom affiché" value={draft.display_name} onChange={set("display_name")} error={errors.display_name} />
        <Field label="Niveau d'études" list="levels" value={draft.education_level} onChange={set("education_level")} error={errors.education_level} placeholder="Ex. Baccalauréat" />
        <datalist id="levels">{LEVELS.map((l) => <option key={l} value={l} />)}</datalist>
        <TagInput label="Centres d'intérêt" value={draft.interests} onChange={(interests) => setDraft((d) => ({ ...d, interests }))} />
        <Field label="Objectif professionnel" error={errors.career_goal} hint={`${draft.career_goal.length} / 500`}>
          {(p) => <textarea rows={3} maxLength={500} value={draft.career_goal} onChange={set("career_goal")} {...p} />}
        </Field>
        <p className="muted">Ces informations sont enregistrées dans votre compte. Elles ne sont pas encore utilisées par l'assistant.</p>
        <button className="btn btn--primary" disabled={busy}>{busy ? "Enregistrement…" : "Enregistrer"}</button>
      </form>
    </>
  );
}
