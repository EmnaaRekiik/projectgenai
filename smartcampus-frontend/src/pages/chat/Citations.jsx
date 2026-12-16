import { useEffect, useRef } from "react";

// Citations d'une réponse sourcée (RAG) : `assistant_message.sources` renvoyé par le serveur.
// Chaque source : { index, document_id, title, version_number, page_number, section_title, excerpt, score, cited }.
// `index` est le numéro [n] employé dans le texte de la réponse. Tout est affiché en texte brut (jamais de HTML).

const EXCERPT_MAX = 300; // le serveur tronque déjà à 300 caractères

/** Normalise `sources` : tableau trié par numéro de citation, entrées invalides ignorées. */
export function normalizeSources(raw) {
  if (!Array.isArray(raw)) return [];
  return raw
    .filter((s) => s && Number.isInteger(s.index) && typeof s.title === "string")
    .sort((a, b) => a.index - b.index);
}

/**
 * Transforme une ligne de réponse en nœuds React : chaque « [n] » qui correspond à une vraie source
 * devient un bouton ; un « [n] » sans source associée reste du texte (le modèle peut inventer un numéro).
 */
export function renderLineWithCitations(line, knownIndexes, onOpen) {
  if (!line) return "\u00a0";
  if (!knownIndexes || knownIndexes.size === 0) return line;
  const nodes = [];
  let last = 0;
  for (const match of line.matchAll(/\[(\d{1,3})\]/g)) {
    const n = Number(match[1]);
    if (!knownIndexes.has(n)) continue;
    if (match.index > last) nodes.push(line.slice(last, match.index));
    nodes.push(
      <button
        key={`${match.index}-${n}`}
        type="button"
        className="cite-ref"
        aria-label={`Voir la source ${n}`}
        onClick={() => onOpen(n)}
      >
        [{n}]
      </button>
    );
    last = match.index + match[0].length;
  }
  if (nodes.length === 0) return line;
  if (last < line.length) nodes.push(line.slice(last));
  return nodes;
}

function locationParts(source) {
  const parts = [];
  if (Number.isFinite(source.version_number)) parts.push(`version ${source.version_number}`);
  if (Number.isFinite(source.page_number)) parts.push(`page ${source.page_number}`);
  if (source.section_title) parts.push(`section « ${source.section_title} »`);
  return parts;
}

/**
 * Liste repliable des passages utilisés pour répondre.
 * `open` / `onToggle` sont pilotés par la bulle, pour qu'un clic sur « [n] » dans le texte ouvre la liste
 * et amène le focus sur la source correspondante. `focus` = { index, nonce } : le nonce change à chaque clic,
 * ce qui permet de revenir sur la même source après avoir fait défiler la liste.
 */
export function CitationList({ sources, idPrefix, open, onToggle, focus }) {
  const itemRefs = useRef({});

  useEffect(() => {
    if (!open || !focus) return;
    const el = itemRefs.current[focus.index];
    if (!el) return;
    el.scrollIntoView?.({ block: "nearest" });
    el.focus?.({ preventScroll: true });
  }, [open, focus]);

  if (sources.length === 0) return null;
  const citedCount = sources.filter((s) => s.cited).length;

  return (
    <details className="bubble__sources cites" open={open} onToggle={(e) => onToggle(e.currentTarget.open)}>
      <summary>
        Sources de la réponse ({sources.length})
        {citedCount > 0 && <span className="cites__count"> — {citedCount} citée{citedCount > 1 ? "s" : ""} dans le texte</span>}
      </summary>
      <ol className="cites__list">
        {sources.map((s) => {
          const where = locationParts(s);
          return (
            <li
              key={s.index}
              id={`${idPrefix}-src-${s.index}`}
              ref={(el) => { itemRefs.current[s.index] = el; }}
              tabIndex={-1}
              className={`cite ${s.cited ? "cite--used" : ""} ${focus?.index === s.index ? "cite--focus" : ""}`}
            >
              <p className="cite__head">
                <span className="cite__num">[{s.index}]</span>
                <strong className="cite__title" dir="auto">{s.title}</strong>
              </p>
              {where.length > 0 && <p className="cite__where">{where.join(", ")}</p>}
              <p className="cite__status">{s.cited ? "Citée dans la réponse" : "Consultée, non citée dans le texte"}</p>
              {s.excerpt && (
                <blockquote className="cite__excerpt" dir="auto">
                  {s.excerpt}{s.excerpt.length >= EXCERPT_MAX ? "…" : ""}
                </blockquote>
              )}
            </li>
          );
        })}
      </ol>
      <p className="bubble__note">
        Extraits des documents publiés par l'établissement. Vérifiez toujours les informations auprès de la source officielle.
      </p>
    </details>
  );
}
