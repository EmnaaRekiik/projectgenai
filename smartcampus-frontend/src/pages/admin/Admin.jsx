import { useState } from "react";
import { adminApi } from "../../api/admin";
import { staffUsersApi } from "../../api/staff";
import { humanMessage } from "../../api/errors";
import { useStaffAuth } from "../../auth/StaffAuth";
import { can, ROLE_LABELS } from "../../lib/permissions";
import { useAsync } from "../../lib/useAsync";
import { formatDateTime } from "../../lib/format";
import { Alert, Spinner } from "../../components/ui";
import Pagination from "../../components/Pagination";

const TYPES = ["BROCHURE", "FAQ", "REGULATION", "TUITION_GRID", "PROGRAM_SHEET", "OTHER"];
const STATUS = { DRAFT: "Brouillon", PUBLISHED: "Publié", ARCHIVED: "Retiré" };
const JOBS = { PENDING: "En attente", RUNNING: "En cours", SUCCEEDED: "Réussie", FAILED: "Échouée", CANCELLED: "Annulée" };
const options = (map) => Object.entries(map).map(([v, l]) => <option key={v} value={v}>{l}</option>);

// Exécute une action (avec confirmation éventuelle), affiche le résultat puis recharge.
function useAction(reload) {
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState(false);
  async function run(fn, success, question) {
    if (question && !window.confirm(question)) return false;
    setBusy(true); setMsg(null);
    try { await fn(); setMsg({ type: "success", text: success }); reload(); return true; }
    catch (e) {
      const detail = typeof e.detail === "string" && e.status !== 409 ? ` ${e.detail}` : "";
      const fields = Object.entries(e.fieldErrors ?? {}).map(([k, v]) => `${k} : ${v}`).join(" ");
      setMsg({ type: "error", text: `${humanMessage(e)}${fields ? ` ${fields}` : detail}` });
      return false;
    } finally { setBusy(false); }
  }
  return { run, busy, alert: msg && <Alert type={msg.type}>{msg.text}</Alert> };
}

function State({ q, empty, children }) {
  if (q.error) return <Alert type="error">{humanMessage(q.error)}</Alert>;
  if (!q.data) return <Spinner />;
  return empty ? <p className="muted">Aucun élément.</p> : children;
}

function Table({ head, children }) {
  return (
    <div className="table-wrap"><table className="table">
      <thead><tr>{head.map((h) => <th key={h}>{h}</th>)}</tr></thead>
      <tbody>{children}</tbody>
    </table></div>
  );
}

export function Stats() {
  const { user } = useStaffAuth();
  const q = useAsync(async () => {
    const out = [];
    const add = async (label, fn) => out.push([label, await fn().catch(() => "Indisponible")]);
    const count = (status) => () => adminApi.documents({ status, limit: 1 }).then((r) => r.total);
    const jobs = (s) => () => adminApi.jobs(s).then((r) => (r.length === 200 ? "200+" : r.length));
    await add("Backend", () => adminApi.health().then(() => "Connecté"));
    if (can.readCatalogue(user)) {
      await add("Documents", count());
      for (const [s, l] of Object.entries(STATUS)) await add(`Documents : ${l.toLowerCase()}`, count(s));
      for (const s of ["PENDING", "RUNNING", "SUCCEEDED", "FAILED"]) await add(`Tâches : ${JOBS[s].toLowerCase()}`, jobs(s));
    }
    if (can.manageStaff(user)) await add("Comptes du personnel", () => staffUsersApi.list().then((r) => r.length));
    return out;
  });
  return (
    <State q={q}>
      <dl className="kv card">{q.data?.map(([l, v]) => [<dt key={l}>{l}</dt>, <dd key={`${l}v`}>{v}</dd>])}</dl>
      <button className="btn btn--ghost" onClick={q.reload}>Actualiser</button>
    </State>
  );
}

export function Documents() {
  const { user } = useStaffAuth();
  const [f, setF] = useState({ q: "", doc_type: "", status: "" });
  const [page, setPage] = useState(1);
  const list = useAsync(
    () => adminApi.documents({ ...f, q: f.q.length > 1 ? f.q : "", limit: 20, offset: (page - 1) * 20 }),
    [f.q, f.doc_type, f.status, page]);
  const inst = useAsync(adminApi.institutions);
  const act = useAction(list.reload);
  const filter = (k) => (e) => { setF({ ...f, [k]: e.target.value }); setPage(1); };
  async function upload(e) {
    e.preventDefault();
    const el = e.currentTarget;
    const form = new FormData(el);
    for (const k of ["program_id", "language"]) if (!form.get(k)) form.delete(k);
    if (await act.run(() => adminApi.upload(form), "Document ajouté en brouillon.")) el.reset();
  }
  const mine = inst.data?.filter((i) => can.editInstitution(user, i.id));
  return (
    <>
      <h1>Documents</h1>
      {act.alert}
      {can.editCatalogue(user) && (
        <form className="card panel" onSubmit={upload}>
          <label>Titre<input name="title" aria-label="Titre" placeholder="Titre" required minLength={2} maxLength={220} /></label>
          <label>Institution<select name="institution_id" aria-label="Institution" required>
            {mine?.map((i) => <option key={i.id} value={i.id}>{i.code}</option>)}
          </select></label>
          <label>Type<select name="doc_type" aria-label="Type">{TYPES.map((t) => <option key={t}>{t}</option>)}</select></label>
          <label>ID du programme<input name="program_id" aria-label="ID du programme" placeholder="ID du programme (facultatif)" /></label>
          <label>Langue<input name="language" aria-label="Langue" placeholder="Langue : fr, ar, en" minLength={2} maxLength={10} /></label>
          <label>Fichier PDF<input name="file" type="file" aria-label="Fichier PDF" accept=".pdf" required /></label>
          <button className="btn btn--primary" disabled={act.busy}>{act.busy ? "Envoi…" : "Ajouter"}</button>
        </form>
      )}
      <div className="toolbar">
        <input aria-label="Rechercher" placeholder="Rechercher un titre" value={f.q} onChange={filter("q")} />
        <select aria-label="Filtrer par type" value={f.doc_type} onChange={filter("doc_type")}>
          <option value="">Tous les types</option>{TYPES.map((t) => <option key={t}>{t}</option>)}
        </select>
        <select aria-label="Filtrer par statut" value={f.status} onChange={filter("status")}>
          <option value="">Tous les statuts</option>{options(STATUS)}
        </select>
      </div>
      <State q={list} empty={!list.data?.items.length}>
        <Table head={["Titre", "Type", "Langue", "Statut", "Versions", "Actions"]}>
          {list.data?.items.map((d) => (
            <tr key={d.id}>
              <td><strong>{d.title}</strong><br /><small className="muted">{d.id}</small></td>
              <td>{d.doc_type}</td><td>{d.language ?? "—"}</td><td><span className="badge">{STATUS[d.status]}</span></td>
              <td><details><summary>{d.versions.length}</summary>
                {d.versions.map((v) => <div key={v.id}>v{v.version_number} : {v.original_filename}{v.is_current && " (courante)"}, {formatDateTime(v.created_at)}</div>)}
              </details></td>
              <td>{can.editInstitution(user, d.institution_id) && (
                <>
                  <button className="btn btn--ghost" disabled={act.busy} onClick={() => d.status === "PUBLISHED"
                    ? act.run(() => adminApi.action(d.id, "unpublish"), "Retrait demandé.", `Dépublier « ${d.title} » ?`)
                    : act.run(() => adminApi.action(d.id, "publish"), "Publication demandée, voir Ingestion.", `Publier « ${d.title} » ?`)}>
                    {d.status === "PUBLISHED" ? "Dépublier" : "Publier"}
                  </button>
                  <button className="btn btn--danger" disabled={act.busy}
                    onClick={() => act.run(() => adminApi.remove(d.id), "Document supprimé.", `Supprimer « ${d.title} » ?`)}>Supprimer</button>
                </>
              )}</td>
            </tr>
          ))}
        </Table>
        <Pagination page={page} total={list.data?.total ?? 0} pageSize={20} onChange={setPage} />
      </State>
    </>
  );
}

export function Ingestion() {
  const { user } = useStaffAuth();
  const [status, setStatus] = useState("FAILED");
  const [docId, setDocId] = useState("");
  const id = /^[0-9a-f-]{36}$/i.test(docId.trim()) ? docId.trim() : "";
  const jobs = useAsync(() => (id ? adminApi.documentJobs(id) : adminApi.jobs(status)), [status, id]);
  const check = useAsync(adminApi.consistency);
  const act = useAction(() => { jobs.reload(); check.reload(); });
  const editor = can.editCatalogue(user);
  return (
    <>
      <h1>Ingestion</h1>
      {act.alert}
      <div className="toolbar">
        <select aria-label="État" value={status} disabled={!!id} onChange={(e) => setStatus(e.target.value)}>{options(JOBS)}</select>
        <input aria-label="ID du document" placeholder="ID d’un document (toutes ses tâches)" value={docId} onChange={(e) => setDocId(e.target.value)} />
        <button className="btn btn--ghost" onClick={() => { jobs.reload(); check.reload(); }}>Actualiser</button>
      </div>
      <p>Nombre de tâches : {jobs.data?.length ?? "…"}</p>
      <State q={jobs} empty={!jobs.data?.length}>
        <Table head={["Tâche", "Action", "État", "Tentatives", "Créée", "Terminée", "Erreur", ""]}>
          {jobs.data?.map((j) => (
            <tr key={j.id}>
              <td><small>{j.id}</small></td><td>{j.action}</td><td><span className="badge">{JOBS[j.status]}</span></td>
              <td>{j.attempts}/{j.max_attempts}</td><td>{formatDateTime(j.created_at)}</td>
              <td>{formatDateTime(j.finished_at) ?? "—"}</td><td>{j.error_message ?? "—"}</td>
              <td>{editor && j.status === "FAILED" && (
                <button className="btn btn--ghost" disabled={act.busy} onClick={() => act.run(() => adminApi.retry(j.id), "Tâche relancée.")}>Relancer</button>
              )}</td>
            </tr>
          ))}
        </Table>
      </State>
      <h2>Cohérence de l’index</h2>
      <State q={check}>
        <p>{check.data?.healthy ? "Aucune incohérence." : `${check.data?.issues.length} incohérence(s).`}</p>
        <ul>{check.data?.issues.map((i, n) => <li key={n}>{i.title} : {i.kind}, {i.detail}</li>)}</ul>
        {editor && !check.data?.healthy && (
          <button className="btn btn--danger" disabled={act.busy}
            onClick={() => act.run(adminApi.repair, "Réparations mises en file.", "Lancer la réparation de l’index ?")}>Réparer</button>
        )}
      </State>
    </>
  );
}

export function Staff() {
  const { user } = useStaffAuth();
  const list = useAsync(staffUsersApi.list);
  const inst = useAsync(adminApi.institutions);
  const act = useAction(list.reload);
  const [search, setSearch] = useState("");
  const [role, setRole] = useState("DIRECTION");
  const code = (id) => inst.data?.find((i) => i.id === id)?.code ?? "—";
  const needed = { ACADEMIC_IIT: "IIT", ACADEMIC_ISB: "ISB" }[role];
  const rows = list.data?.filter((u) => `${u.display_name} ${u.email}`.toLowerCase().includes(search.toLowerCase()));
  async function create(e) {
    e.preventDefault();
    const el = e.currentTarget;
    const data = Object.fromEntries(new FormData(el));
    data.institution_id = inst.data?.find((i) => i.code === needed)?.id ?? null;
    if (await act.run(() => staffUsersApi.create(data), "Compte créé.")) { el.reset(); setRole("DIRECTION"); }
  }
  return (
    <>
      <h1>Comptes staff</h1>
      {act.alert}
      <form className="card panel" onSubmit={create}>
        <label>Nom<input name="display_name" aria-label="Nom" placeholder="Nom" required minLength={2} /></label>
        <label>E-mail<input name="email" type="email" aria-label="E-mail" placeholder="E-mail" required /></label>
        <label>Mot de passe<input name="password" type="password" aria-label="Mot de passe" placeholder="Mot de passe (12 caractères min.)" required minLength={12} autoComplete="new-password" /></label>
        <label>Rôle<select name="role" aria-label="Rôle" value={role} onChange={(e) => setRole(e.target.value)}>{options(ROLE_LABELS)}</select></label>
        <button className="btn btn--primary" disabled={act.busy}>Créer le compte</button>
      </form>
      <div className="toolbar"><input aria-label="Rechercher" placeholder="Rechercher nom ou e-mail" value={search} onChange={(e) => setSearch(e.target.value)} /></div>
      <State q={list} empty={!rows?.length}>
        <Table head={["Nom", "E-mail", "Rôle", "Institution", "État", ""]}>
          {rows?.map((u) => (
            <tr key={u.id}>
              <td>{u.display_name}</td><td>{u.email}</td><td>{ROLE_LABELS[u.role] ?? u.role}</td>
              <td>{code(u.institution_id)}</td><td>{u.is_active ? "Actif" : "Inactif"}</td>
              <td>{u.is_active && u.id !== user.id && (
                <button className="btn btn--danger" disabled={act.busy}
                  onClick={() => act.run(() => staffUsersApi.deactivate(u.id), "Compte désactivé.", `Désactiver ${u.email} ?`)}>Désactiver</button>
              )}</td>
            </tr>
          ))}
        </Table>
      </State>
    </>
  );
}
