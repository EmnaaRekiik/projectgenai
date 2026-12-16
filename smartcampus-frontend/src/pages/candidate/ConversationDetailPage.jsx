import { Link, useNavigate, useParams } from "react-router-dom";
import { conversationsApi, ApiError, humanMessage } from "../../api";
import { useAsync } from "../../lib/useAsync";
import { formatDateTime } from "../../lib/format";
import { Alert, Spinner } from "../../components/ui";
import MessageList from "../chat/MessageList";
import { useState } from "react";

async function loadAll(id) {
  const all = [];
  let offset = 0;
  for (;;) {
    const page = await conversationsApi.messages(id, { limit: 200, offset });
    all.push(...page.items);
    offset += page.items.length;
    if (page.items.length === 0 || offset >= page.total) break;
  }
  return all;
}

export default function ConversationDetailPage() {
  const { conversationId } = useParams();
  const navigate = useNavigate();
  const conv = useAsync(() => conversationsApi.get(conversationId), [conversationId]);
  const msgs = useAsync(() => loadAll(conversationId), [conversationId]);
  const [error, setError] = useState(null);

  if (conv.error) {
    const missing = conv.error instanceof ApiError && conv.error.status === 404;
    return (
      <div className="center-text">
        <h1>{missing ? "Conversation introuvable" : "Erreur"}</h1>
        <p>{missing ? "Cette conversation n'existe pas ou a été supprimée." : humanMessage(conv.error)}</p>
        <Link to="/mon-espace/conversations" className="btn btn--primary">Retour aux conversations</Link>
      </div>
    );
  }
  if (!conv.data) return <Spinner />;

  async function remove() {
    if (!window.confirm("Supprimer définitivement cette conversation ?")) return;
    try {
      await conversationsApi.remove(conversationId);
      navigate("/mon-espace/conversations", { replace: true });
    } catch (err) {
      setError(humanMessage(err));
    }
  }

  const messages = (msgs.data ?? []).map((m) => ({
    key: m.id, role: m.role, content: m.content, created_at: m.original_created_at ?? m.created_at, status: "ok",
  }));

  return (
    <>
      <p><Link to="/mon-espace/conversations">← Mes conversations</Link></p>
      <div className="chat__head">
        <div>
          <h1>{conv.data.title ?? "Conversation sans titre"}</h1>
          <p className="muted">
            {conv.data.message_count} message(s) · enregistrée le {formatDateTime(conv.data.claimed_at ?? conv.data.created_at)} · copie en lecture seule
          </p>
        </div>
        <button className="btn btn--ghost" onClick={remove}>Supprimer</button>
      </div>
      <Alert type="error">{error ?? (msgs.error && humanMessage(msgs.error))}</Alert>
      {msgs.loading && !msgs.data ? <Spinner /> : (
        <section className="chat chat--readonly" aria-label="Conversation enregistrée">
          <MessageList messages={messages} autoScroll={false} />
        </section>
      )}
    </>
  );
}
