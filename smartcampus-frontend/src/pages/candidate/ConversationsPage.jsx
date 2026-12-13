import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { conversationsApi, humanMessage } from "../../api";
import { formatDate } from "../../lib/format";
import { Alert, Spinner } from "../../components/ui";

const PAGE = 20; // le backend renvoie une liste simple (sans total) : s'il y a PAGE éléments, il y en a peut-être d'autres

export default function ConversationsPage() {
  const [items, setItems] = useState(null);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const load = useCallback(async (offset) => {
    setLoading(true);
    setError(null);
    try {
      const page = await conversationsApi.list({ limit: PAGE, offset });
      setItems((prev) => (offset === 0 ? page : [...(prev ?? []), ...page]));
      setHasMore(page.length === PAGE);
    } catch (err) {
      setError(humanMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(0); }, [load]);

  async function remove(conv) {
    if (!window.confirm("Supprimer définitivement cette conversation ?")) return;
    try {
      await conversationsApi.remove(conv.id);
      setItems((list) => list.filter((c) => c.id !== conv.id));
    } catch (err) {
      setError(humanMessage(err));
    }
  }

  return (
    <>
      <h1>Mes conversations</h1>
      <p className="muted">Conversations de l'assistant que vous avez choisi d'enregistrer. Ce sont des copies en lecture seule.</p>
      <Alert type="error">{error}</Alert>
      {loading && !items && <Spinner />}
      {items?.length === 0 && (
        <div className="card empty">
          <p>Aucune conversation enregistrée.</p>
          <p className="muted">Discutez avec l'assistant, puis cliquez sur « Enregistrer dans mon espace ».</p>
          <Link to="/assistant" className="btn btn--primary">Ouvrir l'assistant</Link>
        </div>
      )}
      <ul className="conv-list">
        {items?.map((c) => (
          <li key={c.id} className="card conv-item">
            <div>
              <h2 className="item-title"><Link to={`/mon-espace/conversations/${c.id}`}>{c.title ?? "Conversation sans titre"}</Link></h2>
              <p className="muted">
                {c.message_count} message{c.message_count > 1 ? "s" : ""} · enregistrée le {formatDate(c.claimed_at ?? c.created_at)}
                {c.status === "ARCHIVED" && <> · <span className="badge">Archivée</span></>}
              </p>
            </div>
            <button className="btn btn--ghost" onClick={() => remove(c)} aria-label={`Supprimer ${c.title ?? "la conversation"}`}>Supprimer</button>
          </li>
        ))}
      </ul>
      {hasMore && <button className="btn btn--ghost" disabled={loading} onClick={() => load(items.length)}>{loading ? "Chargement…" : "Charger plus"}</button>}
    </>
  );
}
