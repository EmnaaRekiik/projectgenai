import { health, institutionsApi, programsApi, humanMessage } from "../api";
import { useAsync } from "../lib/useAsync";

// Page de test de la Partie 1 : prouve que proxy + client API + contrat fonctionnent.
export default function ConnectionCheck() {
  const ready = useAsync((signal) => health.ready(signal), []);
  const inst = useAsync((signal) => institutionsApi.list(signal), []);
  const progs = useAsync((signal) => programsApi.list({ limit: 5 }, signal), []);

  return (
    <main style={{ maxWidth: 720, margin: "40px auto", fontFamily: "system-ui", padding: 16 }}>
      <h1>SmartCampus AI — test de connexion</h1>
      <Block title="GET /health/ready" state={ready} render={(d) => <pre>{JSON.stringify(d, null, 2)}</pre>} />
      <Block title="GET /institutions" state={inst} render={(d) => (
        <ul>{d.map((i) => <li key={i.id}>{i.code} — {i.name}</li>)}{d.length === 0 && <li>Aucun établissement</li>}</ul>
      )} />
      <Block title="GET /programs (5 premiers)" state={progs} render={(d) => (
        <p>{d.total} formation(s) publiée(s) vérifiée(s).</p>
      )} />
    </main>
  );
}

function Block({ title, state, render }) {
  return (
    <section style={{ marginBottom: 24 }}>
      <h2 style={{ fontSize: 16 }}><code>{title}</code></h2>
      {state.loading && <p>Chargement…</p>}
      {state.error && <p style={{ color: "crimson" }}>❌ {humanMessage(state.error)}</p>}
      {state.data && <div style={{ color: "green" }}>✅ {render(state.data)}</div>}
    </section>
  );
}
