import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { programsApi, humanMessage } from "../../api";
import { PROGRAM_LEVELS } from "../../config";
import { useAsync } from "../../lib/useAsync";
import { useDebounce } from "../../lib/useDebounce";
import { useInstitutions } from "../../lib/useInstitutions";
import { Alert, Spinner } from "../../components/ui";
import Pagination from "../../components/Pagination";
import ProgramCard from "./ProgramCard";

const PAGE_SIZE = 12;
const Q_MIN = 2; // le backend renvoie 422 si q < 2 caractères

export default function CatalogPage() {
  // Les filtres vivent dans l'URL : lien partageable, bouton « retour » fonctionnel.
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const institution = params.get("institution") ?? "";
  const level = params.get("level") ?? "";
  const page = Math.max(1, Number(params.get("page")) || 1);

  const { institutions, byId } = useInstitutions();

  // Champ de recherche local (saisie fluide) -> poussé dans l'URL après 400 ms d'inactivité.
  const [text, setText] = useState(q);
  const debounced = useDebounce(text.trim(), 400);

  function update(changes, { resetPage = true } = {}) {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(changes)) {
      if (v) next.set(k, v);
      else next.delete(k);
    }
    if (resetPage) next.delete("page");
    setParams(next, { replace: true });
  }

  useEffect(() => {
    const effective = debounced.length >= Q_MIN ? debounced : "";
    if (effective !== q) update({ q: effective });
  }, [debounced]); // eslint-disable-line react-hooks/exhaustive-deps

  const { data, error, loading, reload } = useAsync(
    (signal) =>
      programsApi.list(
        {
          institution_id: institution || undefined,
          level: level || undefined,
          q: q || undefined,
          limit: PAGE_SIZE,
          offset: (page - 1) * PAGE_SIZE,
        },
        signal
      ),
    [q, institution, level, page]
  );

  const hasFilters = !!(q || institution || level);
  const items = data?.items ?? [];

  function resetAll() {
    setText("");
    setParams({}, { replace: true });
  }

  return (
    <div className="container">
      <h1>Formations</h1>
      <p className="muted">
        Seules les formations publiées et vérifiées avec une source officielle sont affichées.
      </p>

      <form className="filters card" role="search" onSubmit={(e) => e.preventDefault()}>
        <div className="field">
          <label htmlFor="f-q">Rechercher</label>
          <input
            id="f-q"
            type="search"
            placeholder="Titre, code ou mot-clé…"
            value={text}
            onChange={(e) => setText(e.target.value)}
            aria-describedby="f-q-hint"
          />
          {text.trim().length === 1 && (
            <small id="f-q-hint" className="field__hint">Saisissez au moins {Q_MIN} caractères.</small>
          )}
        </div>
        <div className="field">
          <label htmlFor="f-inst">Établissement</label>
          <select id="f-inst" value={institution} onChange={(e) => update({ institution: e.target.value })}>
            <option value="">Tous</option>
            {institutions.map((i) => (
              <option key={i.id} value={i.id}>{i.code} — {i.name}</option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="f-level">Niveau</label>
          <select id="f-level" value={level} onChange={(e) => update({ level: e.target.value })}>
            <option value="">Tous</option>
            {Object.entries(PROGRAM_LEVELS).map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>
        </div>
        {hasFilters && (
          <button type="button" className="btn btn--ghost filters__reset" onClick={resetAll}>
            Réinitialiser
          </button>
        )}
      </form>

      {error && (
        <Alert type="error">
          {humanMessage(error)}{" "}
          <button className="link-btn" onClick={reload}>Réessayer</button>
        </Alert>
      )}

      {loading && !data && <Spinner label="Chargement des formations…" />}

      {data && (
        <>
          <p className="result-count" aria-live="polite">
            {data.total} formation{data.total > 1 ? "s" : ""}
            {loading && " — mise à jour…"}
          </p>

          {items.length === 0 ? (
            <div className="card empty">
              {hasFilters ? (
                <>
                  <p>Aucune formation ne correspond à votre recherche.</p>
                  <button className="btn btn--ghost" onClick={resetAll}>Voir toutes les formations</button>
                </>
              ) : (
                <p>
                  Aucune formation n'est encore publiée. Elles apparaîtront ici dès que le personnel
                  les aura publiées avec une source officielle vérifiée.
                </p>
              )}
            </div>
          ) : (
            <div className={`program-grid${loading ? " is-loading" : ""}`} aria-busy={loading}>
              {items.map((p) => (
                <ProgramCard key={p.id} program={p} institution={byId[p.institution_id]} />
              ))}
            </div>
          )}

          <Pagination
            page={page}
            total={data.total}
            pageSize={PAGE_SIZE}
            onChange={(p) => {
              update({ page: p > 1 ? String(p) : "" }, { resetPage: false });
              window.scrollTo({ top: 0, behavior: "smooth" });
            }}
          />
        </>
      )}
    </div>
  );
}
