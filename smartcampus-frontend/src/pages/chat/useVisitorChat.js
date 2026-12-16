import { useCallback, useEffect, useRef, useState } from "react";
import { visitorApi, ApiError } from "../../api";
import { persistent, KEYS } from "../../lib/storage";
import { CHAT_TIMEOUT_MS } from "../../config";
import { describeChatError } from "./chatErrors";

// Le serveur coupe le modèle après LLM_TIMEOUT_SECONDS et répond 504.
// Ce délai client n'est qu'un filet de sécurité si le serveur ne répond plus du tout.
export const CLIENT_TIMEOUT_MS = CHAT_TIMEOUT_MS;

let seq = 0;
const uid = () => `local-${Date.now()}-${++seq}`;

// `sources` : passages cités d'une réponse sourcée (null pour un message utilisateur ou une réponse d'orientation).
// Passer par ici garantit qu'ils sont aussi affichés quand l'historique est rechargé depuis le serveur.
const fromServer = (m) => ({
  key: m.id, id: m.id, sequence: m.sequence, role: m.role,
  content: m.content, created_at: m.created_at, status: "ok",
  sources: Array.isArray(m.sources) ? m.sources : [],
});

// useState + ref synchronisée : évite les valeurs périmées dans les fonctions asynchrones.
function useStateRef(initial) {
  const [value, setValue] = useState(initial);
  const ref = useRef(initial);
  const set = useCallback((update) => {
    ref.current = typeof update === "function" ? update(ref.current) : update;
    setValue(ref.current);
  }, []);
  return [value, set, ref];
}

async function loadAllMessages(session) {
  const all = [];
  let offset = 0;
  for (;;) {
    const page = await visitorApi.listMessages(session.id, { limit: 100, offset }, session.token);
    all.push(...page.items);
    offset += page.items.length;
    if (page.items.length === 0 || offset >= page.total) break;
  }
  return all.map(fromServer);
}

/**
 * Logique complète du chat visiteur.
 *  - La session anonyme est créée PARESSEUSEMENT au premier message (pas de ligne en base ni de
 *    quota consommé pour un simple visiteur de la page).
 *  - Le jeton est conservé dans localStorage pour reprendre la conversation (TTL serveur 24 h).
 *  - Un tour de chat est atomique côté serveur : en cas d'erreur, ni le message ni la réponse
 *    ne sont enregistrés -> on peut réessayer sans doublon.
 *  - Cas ambigu (coupure réseau, délai client) : le serveur a peut-être terminé le tour ; on
 *    resynchronise l'historique avant de déclarer l'échec.
 */
export function useVisitorChat() {
  const [session, setSession, sessionRef] = useStateRef(null);
  const [messages, setMessages, messagesRef] = useStateRef([]);
  const [phase, setPhase, phaseRef] = useStateRef("loading"); // loading | ready | sending
  const [notice, setNotice] = useState(null); // { type, text, kind }
  const controllerRef = useRef(null);

  // ---- Restauration au chargement ----
  const restore = useCallback(async () => {
    const stored = persistent.get(KEYS.visitorSession);
    if (!stored?.id || !stored?.token) return setPhase("ready");
    if (stored.expires_at && new Date(stored.expires_at).getTime() <= Date.now()) {
      persistent.remove(KEYS.visitorSession);
      return setPhase("ready");
    }
    setPhase("loading");
    try {
      const history = await loadAllMessages(stored);
      setSession(stored);
      setMessages(history);
    } catch (error) {
      if (error instanceof ApiError && [401, 404, 410].includes(error.status)) {
        persistent.remove(KEYS.visitorSession);
        setNotice({ type: "info", text: "Votre précédente conversation a expiré ou n'est plus disponible.", kind: "none" });
      } else {
        setSession(stored); // on garde le jeton : l'erreur est probablement temporaire
        setNotice({ type: "error", text: "Impossible de recharger l'historique de la conversation.", kind: "reload" });
      }
    }
    setPhase("ready");
  }, [setPhase, setSession, setMessages]);

  useEffect(() => {
    restore();
    return () => controllerRef.current?.abort("unmount");
  }, [restore]);

  // ---- Session paresseuse ----
  const ensureSession = useCallback(async () => {
    if (sessionRef.current) return sessionRef.current;
    const created = await visitorApi.createSession(); // { id, token, expires_at, ... }
    const stored = { id: created.id, token: created.token, expires_at: created.expires_at };
    persistent.set(KEYS.visitorSession, stored);
    setSession(stored);
    return stored;
  }, [sessionRef, setSession]);

  const markFailed = useCallback((key, error) => {
    const info = describeChatError(error);
    setMessages((list) => list.map((m) => (m.key === key ? { ...m, status: "failed" } : m)));
    setNotice({ type: "error", text: info.text, kind: info.kind });
  }, [setMessages]);

  // ---- Envoi d'un message ----
  const send = useCallback(async (text) => {
    const content = text.trim();
    if (!content || phaseRef.current !== "ready") return;

    const key = uid();
    const confirmedBefore = messagesRef.current.filter((m) => m.status === "ok").length;
    setMessages((list) => [
      ...list.filter((m) => m.status !== "failed"),
      { key, role: "user", content, status: "sending", created_at: new Date().toISOString() },
    ]);
    setNotice(null);
    setPhase("sending");

    const controller = new AbortController();
    controllerRef.current = controller;
    let timedOut = false;
    const timer = setTimeout(() => { timedOut = true; controller.abort("timeout"); }, CLIENT_TIMEOUT_MS);
    let active = null;

    try {
      active = await ensureSession();
      const reply = await visitorApi.chat(active.id, content, active.token, controller.signal);
      setMessages((list) => [
        ...list.filter((m) => m.key !== key),
        fromServer(reply.user_message),
        {
          ...fromServer(reply.assistant_message),
          meta: { catalogueSources: reply.catalogue_sources ?? [], model: reply.model, truncated: reply.truncated_history },
        },
      ]);
    } catch (error) {
      if (error?.name === "AbortError" && !timedOut) return; // changement de page : rien à afficher
      const ambiguous = timedOut || (error instanceof ApiError && error.status === 0);
      if (ambiguous && active) {
        try {
          const history = await loadAllMessages(active);
          if (history.length > confirmedBefore) {
            setMessages(history);
            setNotice({ type: "info", text: "Votre message avait bien été traité : la réponse a été récupérée.", kind: "none" });
            return;
          }
        } catch { /* resynchronisation impossible : on traite comme un échec */ }
      }
      const normalized = error instanceof ApiError ? error : new ApiError({ status: 0, detail: "timeout" });
      markFailed(key, normalized);
    } finally {
      clearTimeout(timer);
      if (controllerRef.current === controller) controllerRef.current = null;
      setPhase("ready");
    }
  }, [ensureSession, markFailed, messagesRef, phaseRef, setMessages, setPhase]);

  const retry = useCallback((key) => {
    const failed = messagesRef.current.find((m) => m.key === key);
    if (!failed) return;
    setMessages((list) => list.filter((m) => m.key !== key));
    send(failed.content);
  }, [messagesRef, send, setMessages]);

  // ---- Nouvelle conversation ----
  // Supprime l'ancienne session côté serveur (best effort). Une conversation déjà enregistrée
  // dans un compte candidat n'est pas affectée : /claim en a COPIÉ les messages.
  const newConversation = useCallback(async ({ resend = false } = {}) => {
    const pending = resend ? messagesRef.current.find((m) => m.status === "failed") : null;
    const old = sessionRef.current;
    persistent.remove(KEYS.visitorSession);
    setSession(null);
    setMessages([]);
    setNotice(null);
    setPhase("ready");
    if (old) visitorApi.deleteSession(old.id, old.token).catch(() => {});
    if (pending) await send(pending.content);
  }, [messagesRef, send, sessionRef, setMessages, setPhase, setSession]);

  return {
    session, messages, phase, notice,
    send, retry, newConversation, reloadHistory: restore,
    dismissNotice: () => setNotice(null),
  };
}
