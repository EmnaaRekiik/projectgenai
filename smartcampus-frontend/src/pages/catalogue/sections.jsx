import { useMemo, useState } from "react";
import { formatMoney, formatPercent, formatValidity } from "../../lib/format";
import SourceNote from "./SourceNote";

export function EmptyTab({ children }) {
  return (
    <div className="card empty">
      <p>{children ?? "Aucune information vérifiée n'est publiée pour le moment."}</p>
    </div>
  );
}

// Les descriptions sont du TEXTE brut : affichées via React (échappées) avec retours à la ligne CSS.
// Jamais de dangerouslySetInnerHTML.
function Text({ children }) {
  return <p className="pre-line">{children}</p>;
}

/* ---------- Présentation + spécialités ---------- */
export function OverviewTab({ program, specializations }) {
  return (
    <>
      <section className="card">
        <h2>Présentation</h2>
        {program.description ? <Text>{program.description}</Text> : <p className="muted">Pas de description.</p>}
        <SourceNote url={program.official_source_url} verifiedAt={program.verified_at} />
      </section>
      <h2 className="section-title">Spécialités</h2>
      {specializations.length === 0 ? (
        <EmptyTab>Aucune spécialité vérifiée n'est publiée pour cette formation.</EmptyTab>
      ) : (
        <div className="stack">
          {specializations.map((s) => (
            <article className="card" key={s.id}>
              <h3 className="item-title">{s.title} <span className="badge">{s.code}</span></h3>
              {s.description && <Text>{s.description}</Text>}
              <SourceNote url={s.official_source_url} verifiedAt={s.verified_at} />
            </article>
          ))}
        </div>
      )}
    </>
  );
}

/* ---------- Programme : matières par semestre ---------- */
export function CoursesTab({ courses, specializations }) {
  const [spec, setSpec] = useState("all"); // "all" | "common" | <specialization_id>

  const filtered = useMemo(() => {
    if (spec === "all") return courses;
    if (spec === "common") return courses.filter((c) => !c.specialization_id);
    return courses.filter((c) => c.specialization_id === spec || !c.specialization_id);
  }, [courses, spec]);

  const bySemester = useMemo(() => {
    const map = new Map();
    for (const c of filtered) {
      if (!map.has(c.semester)) map.set(c.semester, []);
      map.get(c.semester).push(c);
    }
    return [...map.entries()].sort((a, b) => a[0] - b[0]);
  }, [filtered]);

  const specById = Object.fromEntries(specializations.map((s) => [s.id, s]));

  if (courses.length === 0) return <EmptyTab>Aucune matière vérifiée n'est publiée pour le moment.</EmptyTab>;

  return (
    <>
      {specializations.length > 0 && (
        <div className="field field--inline">
          <label htmlFor="c-spec">Spécialité</label>
          <select id="c-spec" value={spec} onChange={(e) => setSpec(e.target.value)}>
            <option value="all">Toutes les matières</option>
            <option value="common">Tronc commun uniquement</option>
            {specializations.map((s) => (
              <option key={s.id} value={s.id}>{s.title} (+ tronc commun)</option>
            ))}
          </select>
        </div>
      )}
      {bySemester.map(([semester, list]) => {
        const known = list.filter((c) => c.credits !== null && c.credits !== undefined);
        const total = known.reduce((sum, c) => sum + c.credits, 0);
        return (
          <section className="card" key={semester}>
            <h2>
              Semestre {semester}
              {known.length > 0 && <span className="muted"> — {total} crédits</span>}
            </h2>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr><th>Code</th><th>Intitulé</th><th>Spécialité</th><th className="num">Crédits</th></tr>
                </thead>
                <tbody>
                  {list.map((c) => (
                    <tr key={c.id}>
                      <td><code>{c.code}</code></td>
                      <td>
                        {c.title}
                        {c.description && <small className="cell-desc">{c.description}</small>}
                      </td>
                      <td>{c.specialization_id ? specById[c.specialization_id]?.title ?? "—" : "Tronc commun"}</td>
                      <td className="num">{c.credits ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        );
      })}
    </>
  );
}

/* ---------- Admission ---------- */
const ADMISSION_GROUPS = [
  { kind: "ADMISSION", title: "Conditions d'admission" },
  { kind: "PREREQUISITE", title: "Prérequis" },
  { kind: "DOCUMENT", title: "Documents requis" },
];

export function AdmissionTab({ rules }) {
  if (rules.length === 0) return <EmptyTab>Aucune condition d'admission vérifiée n'est publiée pour le moment.</EmptyTab>;
  return (
    <>
      <p className="muted">
        Ces informations décrivent les conditions officielles. Le dépôt de dossier en ligne n'est
        pas encore disponible.
      </p>
      {ADMISSION_GROUPS.map(({ kind, title }) => {
        const list = rules.filter((r) => r.kind === kind);
        if (list.length === 0) return null;
        return (
          <section key={kind}>
            <h2 className="section-title">{title}</h2>
            <div className="stack">
              {list.map((r) => (
                <article className="card" key={r.id}>
                  <h3 className="item-title">{r.title}</h3>
                  <Text>{r.description}</Text>
                  {formatValidity(r.valid_from, r.valid_to) && (
                    <p className="validity">{formatValidity(r.valid_from, r.valid_to)}</p>
                  )}
                  <SourceNote url={r.official_source_url} verifiedAt={r.verified_at} />
                </article>
              ))}
            </div>
          </section>
        );
      })}
    </>
  );
}

/* ---------- Frais + modalités de paiement ---------- */
function modeLabel(term) {
  return term.payment_mode === "INSTALLMENTS"
    ? `Paiement en ${term.installments_count} échéances`
    : "Paiement en une fois";
}

export function FeesTab({ tuition, paymentTerms }) {
  // Regroupement par année universitaire, la plus récente d'abord.
  const years = useMemo(() => {
    const set = new Set([...tuition, ...paymentTerms].map((x) => x.academic_year));
    return [...set].sort().reverse();
  }, [tuition, paymentTerms]);

  if (years.length === 0) {
    return <EmptyTab>Aucun tarif vérifié n'est publié pour le moment. Aucun montant n'est affiché tant qu'il n'a pas été confirmé par une source officielle.</EmptyTab>;
  }

  return (
    <>
      {years.map((year) => (
        <section key={year}>
          <h2 className="section-title">Année universitaire {year}</h2>
          <div className="stack">
            {tuition.filter((t) => t.academic_year === year).map((t) => (
              <article className="card fee" key={t.id}>
                <div className="fee__head">
                  <h3 className="item-title">{t.label}</h3>
                  <strong className="fee__amount">{formatMoney(t.amount, t.currency)}</strong>
                </div>
                {t.note && <Text>{t.note}</Text>}
                {formatValidity(t.valid_from, t.valid_to) && <p className="validity">{formatValidity(t.valid_from, t.valid_to)}</p>}
                <SourceNote url={t.official_source_url} verifiedAt={t.verified_at} />
              </article>
            ))}
            {paymentTerms.filter((p) => p.academic_year === year).map((p) => (
              <article className="card" key={p.id}>
                <h3 className="item-title">
                  {p.label} <span className="badge">{modeLabel(p)}</span>
                </h3>
                {p.first_payment_percent && (
                  <p>Premier versement : <strong>{formatPercent(p.first_payment_percent)}</strong></p>
                )}
                {p.schedule_description && <Text>{p.schedule_description}</Text>}
                {p.note && <Text>{p.note}</Text>}
                {formatValidity(p.valid_from, p.valid_to) && <p className="validity">{formatValidity(p.valid_from, p.valid_to)}</p>}
                <SourceNote url={p.official_source_url} verifiedAt={p.verified_at} />
              </article>
            ))}
          </div>
        </section>
      ))}
    </>
  );
}
