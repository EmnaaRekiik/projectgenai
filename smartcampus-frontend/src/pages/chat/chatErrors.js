import { ApiError, humanMessage } from "../../api";

/**
 * Traduit une erreur de POST /visitor/sessions/{id}/chat en message + action proposée.
 * kind :
 *  - "retry"   : réessayer le même message peut réussir (bouton sur la bulle)
 *  - "restart" : la conversation est inutilisable -> proposer d'en démarrer une nouvelle
 *  - "none"    : réessayer ne servira à rien (configuration serveur, message invalide)
 *
 * Codes du backend (app/api/routers/chat.py) :
 *  401/404 session/jeton inconnu · 410 expirée · 409 limite de messages OU réponse déjà en cours
 *  422 contenu invalide · 429 quota · 502 modèle KO · 503 LLM non configuré · 504 délai dépassé
 */
export function describeChatError(error) {
  if (!(error instanceof ApiError)) {
    return { text: "Une erreur inattendue est survenue.", kind: "retry" };
  }
  const detail = typeof error.detail === "string" ? error.detail.toLowerCase() : "";
  switch (error.status) {
    case 0:
      return { text: "Connexion au serveur impossible. Vérifiez votre connexion puis réessayez.", kind: "retry" };
    case 401:
    case 404:
    case 410:
      return { text: "Votre conversation n'est plus disponible (session expirée ou supprimée).", kind: "restart" };
    case 409:
      if (detail.includes("space") || detail.includes("limit")) {
        return { text: "Cette conversation a atteint sa limite de messages.", kind: "restart" };
      }
      // "Another chat response is in progress", "Chat lease expired", "Concurrent chat turn conflict"
      return { text: "Une réponse est déjà en cours de génération. Patientez quelques secondes puis réessayez.", kind: "retry" };
    case 422:
      return { text: "Message invalide : il doit contenir entre 1 et 4000 caractères.", kind: "none" };
    case 429:
      return { text: humanMessage(error), kind: "retry" };
    case 502:
      return { text: "Le modèle d'IA est momentanément indisponible. Réessayez dans un instant.", kind: "retry" };
    case 503:
      return { text: "L'assistant IA n'est pas configuré sur ce serveur. Contactez l'administrateur.", kind: "none" };
    case 504:
      return { text: "Le modèle d'IA a mis trop de temps à répondre. Réessayez, ou posez une question plus courte.", kind: "retry" };
    default:
      return { text: humanMessage(error), kind: "retry" };
  }
}
