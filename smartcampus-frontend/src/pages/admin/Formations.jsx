import { useState } from "react";
import { adminProgramsApi } from "../../api/staff";
import { adminApi } from "../../api/admin";
import { humanMessage } from "../../api/errors";
import { useStaffAuth } from "../../auth/StaffAuth";
import { can } from "../../lib/permissions";
import { useAsync } from "../../lib/useAsync";
import { PROGRAM_LEVELS } from "../../config";
import { Alert, Spinner } from "../../components/ui";
import Pagination from "../../components/Pagination";

const STATUS = { DRAFT: "Brouillon", PUBLISHED: "Publiée", ARCHIVED: "Archivée" };

export default function Formations() {
  const { user } = useStaffAuth();
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [msg, setMsg] = useState(null);
  const list = useAsync(() => adminProgramsApi.list({ q: q.length > 1 ? q : "", offset: (page - 1) * 20 }), [q, page]);
  const inst = useAsync(adminApi.institutions);

  async function run(fn, text) {
    setMsg(null);
    try {
      await fn();
      setMsg({ type: "success", text });
      list.reload();
      return true;
    } catch (e) {
      const detail = typeof e.detail === "string" ? e.detail : Object.entries(e.fieldErrors ?? {}).map((x) => x.join(" : ")).join(" ");
      setMsg({ type: "error", text: `${humanMessage(e)} ${detail}` });
      return false;
    }
  }
  async function create(e) {
    e.preventDefault();
    const el = e.currentTarget;
    const data = Object.fromEntries(new FormData(el));
    if (!data.official_source_url) delete data.official_source_url;
    if (await run(() => adminProgramsApi.create(data), "Formation créée en brouillon.")) el.reset();
  }
  function publish(p) {
    const url = p.official_source_url || window.prompt("URL officielle (https) de la source :");
    if (!url || !window.confirm(`Confirmez-vous avoir vérifié « ${p.title} » sur ${url} ?`)) return;
    run(() => adminProgramsApi.update(p.id, { status: "PUBLISHED", official_source_url: url, verified_at: new Date().toISOString() }), "Formation publiée.");
  }

  return (
    <>
      <h1>Formations</h1>
      {msg && <Alert type={msg.type}>{msg.text}</Alert>}
      {can.editCatalogue(user) && (
        <form className="card panel" onSubmit={create}>
          <label>Institution<select name="institution_id" aria-label="Institution" required>
            {inst.data?.filter((i) => can.editInstitution(user, i.id)).map((i) => <option key={i.id} value={i.id}>{i.code}</option>)}
          </select></label>
          <label>Code<input name="code" aria-label="Code" placeholder="Code (ex. LIC-INFO)" required pattern="[A-Z0-9][A-Z0-9_\-]+" /></label>
          <label>Intitulé<input name="title" aria-label="Intitulé" placeholder="Intitulé" required minLength={2} /></label>
          <label>Niveau<select name="level" aria-label="Niveau">
            {Object.entries(PROGRAM_LEVELS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select></label>
          <label>Source officielle<input name="official_source_url" type="url" aria-label="Source officielle" placeholder="Source officielle https (facultatif)" /></label>
          <button className="btn btn--primary">Créer</button>
        </form>
      )}
      <div className="toolbar">
        <input aria-label="Rechercher" placeholder="Rechercher une formation" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} />
      </div>
      {list.error && <Alert type="error">{humanMessage(list.error)}</Alert>}
      {list.loading && <Spinner />}
      {list.data && !list.data.items.length && <p className="muted">Aucune formation.</p>}
      {!!list.data?.items.length && (
        <div className="table-wrap"><table className="table">
          <thead><tr><th>Code</th><th>Intitulé</th><th>Niveau</th><th>Statut</th><th>Actions</th></tr></thead>
          <tbody>
            {list.data.items.map((p) => (
              <tr key={p.id}>
                <td>{p.code}</td><td>{p.title}</td><td>{PROGRAM_LEVELS[p.level]}</td><td><span className="badge">{STATUS[p.status]}</span></td>
                <td>{can.editInstitution(user, p.institution_id) && (
                  <>
                    {p.status !== "PUBLISHED" && <button className="btn btn--ghost" onClick={() => publish(p)}>Publier</button>}
                    {p.status !== "ARCHIVED" && (
                      <button className="btn btn--danger" onClick={() => window.confirm(`Archiver « ${p.title} » ?`) && run(() => adminProgramsApi.archive(p.id), "Formation archivée.")}>Archiver</button>
                    )}
                  </>
                )}</td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
      <Pagination page={page} total={list.data?.total ?? 0} pageSize={20} onChange={setPage} />
    </>
  );
}
