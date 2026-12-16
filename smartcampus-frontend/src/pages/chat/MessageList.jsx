import { useEffect, useMemo, useRef, useState } from "react";
import { ArchMark } from "../../components/ui";
import { formatTime, safeHttpsUrl } from "../../lib/format";
import { CitationList, normalizeSources, renderLineWithCitations } from "./Citations";

// Références du catalogue officiel transmises au modèle (réponse d'orientation, sans passage documentaire).
function Sources({ meta }) {
  if (!meta) return null;
  const sources = (meta.catalogueSources ?? []).filter((s) => safeHttpsUrl(s.url));
  return (
    <>
      {meta.truncated && (
        <p className="bubble__note">Les messages les plus anciens n'ont pas été transmis au modèle (historique tronqué).</p>
      )}
      {sources.length > 0 && (
        <details className="bubble__sources">
          <summary>Données du catalogue fournies à l'assistant ({sources.length})</summary>
          <ul>
            {sources.map((s) => (
              <li key={s.url + s.title}>
                <a href={safeHttpsUrl(s.url).href} target="_blank" rel="noopener noreferrer">{s.title}</a>
              </li>
            ))}
          </ul>
          <p className="bubble__note">
            Ces références ont été transmises au modèle ; cela ne garantit pas que la réponse les cite
            fidèlement. Vérifiez toujours les informations auprès de la source.
          </p>
        </details>
      )}
    </>
  );
}

function Bubble({ message, onRetry }) {
  const mine = message.role === "user";
  // Citations d'une réponse sourcée : message.sources (= assistant_message.sources côté API).
  const sources = useMemo(() => (mine ? [] : normalizeSources(message.sources)), [mine, message.sources]);
  const knownIndexes = useMemo(() => new Set(sources.map((s) => s.index)), [sources]);
  const [citesOpen, setCitesOpen] = useState(false);
  const [citeFocus, setCiteFocus] = useState(null);
  const openSource = (index) => {
    setCitesOpen(true);
    setCiteFocus({ index, nonce: Date.now() });
  };
  return (
    <li className={`bubble-row ${mine ? "bubble-row--me" : "bubble-row--bot"}`}>
      {!mine && <span className="chat__avatar" aria-hidden="true"><ArchMark size={18} /></span>}
      <div className={`bubble ${mine ? "bubble--me" : "bubble--bot"} ${message.status === "failed" ? "bubble--failed" : ""}`}>
        <span className="sr-only">{mine ? "Vous : " : "Assistant : "}</span>
        {/* dir="auto" par ligne : une réponse peut mêler arabe (droite à gauche) et français. Texte brut, jamais de HTML. */}
        <p className="bubble__text">
          {message.content.split("\n").map((line, i) => (
            <span key={i} dir="auto" className="bubble__line">
              {mine ? (line || "\u00a0") : renderLineWithCitations(line, knownIndexes, openSource)}
            </span>
          ))}
        </p>
        {message.status === "sending" && <p className="bubble__status">Envoi…</p>}
        {message.status === "failed" && (
          <p className="bubble__status bubble__status--error">
            Non envoyé ·{" "}
            <button className="link-btn" onClick={() => onRetry(message.key)}>Réessayer</button>
          </p>
        )}
        {message.status === "ok" && <time className="bubble__time">{formatTime(message.created_at)}</time>}
        {!mine && (
          <CitationList
            sources={sources}
            idPrefix={message.key}
            open={citesOpen}
            onToggle={setCitesOpen}
            focus={citeFocus}
          />
        )}
        {!mine && <Sources meta={message.meta} />}
      </div>
    </li>
  );
}

function Typing() {
  // Un modèle local peut mettre plusieurs dizaines de secondes : on montre que ça avance.
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const id = setInterval(() => setSeconds((n) => n + 1), 1000);
    return () => clearInterval(id);
  }, []);
  return (
    <li className="bubble-row bubble-row--bot">
      <span className="chat__avatar" aria-hidden="true"><ArchMark size={18} /></span>
      <div className="bubble bubble--bot bubble--typing" role="status">
        <span className="dots" aria-hidden="true"><i /><i /><i /></span>
        <span>
          L'assistant rédige sa réponse… {seconds > 4 ? `${seconds} s` : ""}
          {seconds > 25 && <small> Cette réponse prend plus de temps que d'habitude, merci de patienter.</small>}
        </span>
      </div>
    </li>
  );
}

export default function MessageList({ messages, sending, onRetry = () => {}, autoScroll = true }) {
  const bottom = useRef(null);
  useEffect(() => {
    if (autoScroll) bottom.current?.scrollIntoView?.({ block: "end" });
  }, [messages.length, sending, autoScroll]);

  return (
    <ol className="chat__log" role="log" aria-live="polite" aria-label="Conversation">
      {messages.map((m) => <Bubble key={m.key} message={m} onRetry={onRetry} />)}
      {sending && <Typing />}
      <li ref={bottom} aria-hidden="true" />
    </ol>
  );
}
