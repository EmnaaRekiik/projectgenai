import { useEffect, useRef } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useCandidateAuth } from "../../auth/CandidateAuth";
import { Alert, ArchMark, Spinner } from "../../components/ui";
import { formatDateTime } from "../../lib/format";
import { useVisitorChat } from "./useVisitorChat";
import MessageList from "./MessageList";
import Composer from "./Composer";
import ClaimConversation from "./ClaimConversation";

const SUGGESTIONS = [
  { text: "Quelles formations proposez-vous ?" },
  { text: "Quelles sont les conditions d'admission ?" },
  { text: "Quels sont les frais de scolarité ?" },
  { text: "Je ne sais pas quelle filière choisir, pouvez-vous m'aider ?" },
  { text: "3andi bac info, chnowa najem na9ra ?", note: "Arabizi" },
  { text: "عندي باك اقتصاد، شنوة الاختصاصات المتاحة؟", note: "درجة", rtl: true },
];

export default function ChatPage() {
  const { isAuthenticated } = useCandidateAuth();
  const chat = useVisitorChat();
  const { messages, phase, notice, session } = chat;
  const location = useLocation();
  const navigate = useNavigate();
  const sending = phase === "sending";
  const hasFailed = messages.some((m) => m.status === "failed");
  const canClaim = isAuthenticated && !!session && messages.some((m) => m.status === "ok");

  // Message saisi sur la page d'accueil : envoyé une seule fois, quand la session est prête.
  const firstMessage = location.state?.first;
  const handedOver = useRef(false);
  useEffect(() => {
    if (!firstMessage || handedOver.current || phase !== "ready") return;
    handedOver.current = true;
    navigate(location.pathname, { replace: true, state: null }); // évite un renvoi au rechargement
    chat.send(firstMessage);
  }, [firstMessage, phase, chat, navigate, location.pathname]);

  function startNew() {
    if (messages.length > 0 && !window.confirm("Démarrer une nouvelle conversation ? L'historique actuel sera supprimé du serveur.")) return;
    chat.newConversation();
  }

  return (
    <div className="container container--chat">
      <div className="chat__head">
        <div>
          <h1>Assistant d'orientation</h1>
          <p className="muted">Posez vos questions en français, en derja ou en arabizi.</p>
        </div>
        <button className="btn btn--ghost" onClick={startNew} disabled={sending || (messages.length === 0 && !session)}>
          Nouvelle conversation
        </button>
      </div>

      <div className="disclaimer">
        <p>
          L'assistant est une intelligence artificielle : il peut se tromper et ne promet aucune admission.
          Vérifiez les conditions, frais et dates dans <Link to="/formations">le catalogue officiel</Link>.
        </p>
        <details>
          <summary>Données à ne pas écrire</summary>
          <p>Ne communiquez ni numéro de carte d'identité, ni passeport, ni mot de passe, ni coordonnées bancaires.</p>
        </details>
      </div>

      {canClaim && <div className="claim-slot"><ClaimConversation key={session.id} session={session} disabled={sending} /></div>}

      {notice && (
        <Alert type={notice.type}>
          {notice.text}{" "}
          {notice.kind === "restart" && (
            <button className="link-btn" onClick={() => chat.newConversation({ resend: hasFailed })}>
              {hasFailed ? "Nouvelle conversation et renvoyer mon message" : "Nouvelle conversation"}
            </button>
          )}
          {notice.kind === "reload" && <button className="link-btn" onClick={chat.reloadHistory}>Recharger</button>}
        </Alert>
      )}

      <section className="chat" aria-label="Assistant IA">
        {phase === "loading" ? (
          <div className="chat__empty"><Spinner label="Chargement de la conversation…" /></div>
        ) : messages.length === 0 ? (
          <div className="chat__empty">
            <span className="chat__avatar chat__avatar--lg" aria-hidden="true"><ArchMark size={34} /></span>
            <h2>Bonjour. Comment puis-je vous aider ?</h2>
            <p className="muted">Choisissez une question ou écrivez la vôtre.</p>
            <ul className="suggest">
              {SUGGESTIONS.map((s) => (
                <li key={s.text}>
                  <button className="suggest__btn" onClick={() => chat.send(s.text)} disabled={sending} dir={s.rtl ? "rtl" : "ltr"}>
                    <span>{s.text}</span>
                    {s.note && <small>{s.note}</small>}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <MessageList messages={messages} sending={sending} onRetry={chat.retry} />
        )}
        <Composer onSend={chat.send} disabled={sending || phase === "loading"} />
      </section>

      <p className="chat__foot">
        {session
          ? <>Conversation anonyme, supprimée automatiquement le {formatDateTime(session.expires_at)}. </>
          : <>Aucun compte nécessaire : votre conversation sera anonyme et conservée 24 h. </>}
        {!isAuthenticated && <>Pour la conserver, <Link to="/inscription">créez un compte</Link> ou <Link to="/connexion">connectez-vous</Link>.</>}
      </p>
    </div>
  );
}
