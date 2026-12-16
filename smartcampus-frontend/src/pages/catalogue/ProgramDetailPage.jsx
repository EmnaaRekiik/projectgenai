import { Link, useParams, useSearchParams } from "react-router-dom";
import { programsApi, programDetailsApi, DETAIL_KINDS, ApiError, humanMessage } from "../../api";
import { PROGRAM_LEVELS } from "../../config";
import { useAsync } from "../../lib/useAsync";
import { useInstitutions } from "../../lib/useInstitutions";
import { Alert, Spinner } from "../../components/ui";
import { Tabs, TabPanel } from "../../components/Tabs";
import { OverviewTab, CoursesTab, AdmissionTab, FeesTab } from "./sections";

const TAB_IDS = ["presentation", "programme", "admission", "frais"];

export default function ProgramDetailPage() {
  const { programId } = useParams();
  const [params, setParams] = useSearchParams();
  const requested = params.get("onglet");
  const active = TAB_IDS.includes(requested) ? requested : "presentation";

  const { byId } = useInstitutions();
  const program = useAsync((s) => programsApi.get(programId, s), [programId]);

  // Les 5 listes sont chargées en parallèle : changement d'onglet instantané, erreurs isolées.
  const list = (kind) => (s) => programDetailsApi.list(programId, kind, {}, s);
  const specs = useAsync(list(DETAIL_KINDS.specializations), [programId]);
  const courses = useAsync(list(DETAIL_KINDS.courses), [programId]);
  const rules = useAsync(list(DETAIL_KINDS.admissionRules), [programId]);
  const tuition = useAsync(list(DETAIL_KINDS.tuition), [programId]);
  const terms = useAsync(list(DETAIL_KINDS.paymentTerms), [programId]);

  if (program.loading && !program.data) return <div className="container"><Spinner label="Chargement de la formation…" /></div>;

  if (program.error) {
    const notFound = program.error instanceof ApiError && program.error.status === 404;
    return (
      <div className="container container--narrow center-text">
        <h1>{notFound ? "Formation introuvable" : "Erreur"}</h1>
        <p>{notFound ? "Cette formation n'existe pas ou n'est pas publiée." : humanMessage(program.error)}</p>
        <Link to="/formations" className="btn btn--primary">Voir toutes les formations</Link>
      </div>
    );
  }

  const p = program.data;
  const institution = byId[p.institution_id];
  const arr = (state) => state.data ?? [];
  const count = (state) => (state.data ? state.data.length : undefined);

  const tabs = [
    { id: "presentation", label: "Présentation", count: count(specs) },
    { id: "programme", label: "Programme", count: count(courses) },
    { id: "admission", label: "Admission", count: count(rules) },
    { id: "frais", label: "Frais & paiement", count: tuition.data && terms.data ? tuition.data.length + terms.data.length : undefined },
  ];

  const sectionError = (...states) => states.find((s) => s.error);

  function panel(states, render) {
    const failed = sectionError(...states);
    if (failed) {
      return <Alert type="error">{humanMessage(failed.error)}{" "}<button className="link-btn" onClick={() => states.forEach((s) => s.reload())}>Réessayer</button></Alert>;
    }
    if (states.some((s) => s.loading && !s.data)) return <Spinner />;
    return render();
  }

  return (
    <div className="container">
      <p><Link to="/formations">← Toutes les formations</Link></p>

      <header className="detail-head">
        <div className="program-card__badges">
          {institution && <span className="badge badge--primary">{institution.code}</span>}
          <span className="badge">{PROGRAM_LEVELS[p.level] ?? p.level}</span>
          {p.duration_years && <span className="badge">{p.duration_years} an{p.duration_years > 1 ? "s" : ""}</span>}
          <span className="badge">{p.code}</span>
        </div>
        <h1>{p.title}</h1>
        {institution && <p className="muted">{institution.name}</p>}
        <Link to="/assistant" className="btn btn--primary">Poser une question à l'assistant</Link>
      </header>

      <Tabs
        tabs={tabs}
        active={active}
        label="Détails de la formation"
        onChange={(id) => setParams(id === "presentation" ? {} : { onglet: id }, { replace: true })}
      />

      <TabPanel id="presentation" active={active}>
        {panel([specs], () => <OverviewTab program={p} specializations={arr(specs)} />)}
      </TabPanel>
      <TabPanel id="programme" active={active}>
        {panel([courses, specs], () => <CoursesTab courses={arr(courses)} specializations={arr(specs)} />)}
      </TabPanel>
      <TabPanel id="admission" active={active}>
        {panel([rules], () => <AdmissionTab rules={arr(rules)} />)}
      </TabPanel>
      <TabPanel id="frais" active={active}>
        {panel([tuition, terms], () => <FeesTab tuition={arr(tuition)} paymentTerms={arr(terms)} />)}
      </TabPanel>
    </div>
  );
}
