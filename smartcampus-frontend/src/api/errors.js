// Erreur normalisée pour tous les appels API.
export class ApiError extends Error {
  constructor({ status, detail, retryAfter, fieldErrors }) {
    super(typeof detail === "string" ? detail : "Erreur API");
    this.name = "ApiError";
    this.status = status;            // 0 = réseau indisponible
    this.detail = detail;            // string (HTTPException) ou array (422 Pydantic)
    this.retryAfter = retryAfter;    // secondes, pour 429
    this.fieldErrors = fieldErrors;  // { champ: message } pour les formulaires (422)
  }
}

// Traduit une erreur de validation Pydantic en message français lisible.
function frenchValidation(item) {
  const ctx = item.ctx ?? {};
  switch (item.type) {
    case "string_too_short": return `Au moins ${ctx.min_length} caractères.`;
    case "string_too_long": return `Au plus ${ctx.max_length} caractères.`;
    case "too_short": return `Au moins ${ctx.min_length} élément(s).`;
    case "too_long": return `Au plus ${ctx.max_length} élément(s).`;
    case "missing": return "Champ requis.";
    case "value_error":
      if (Array.isArray(item.loc) && item.loc.includes("email")) return "Adresse email invalide.";
      return String(item.msg ?? "").replace(/^Value error, /, "");
    default: return item.msg;
  }
}

// Transforme le tableau de validation FastAPI/Pydantic en { champ: message }.
export function parseValidation(detail) {
  if (!Array.isArray(detail)) return undefined;
  const out = {};
  for (const item of detail) {
    const path = Array.isArray(item.loc) ? item.loc.filter((p) => p !== "body") : [];
    const key = path.join(".") || "_";
    if (!out[key]) out[key] = frenchValidation(item);
  }
  return out;
}

const BY_STATUS = {
  0: "Le serveur est injoignable. Vérifiez que le backend est démarré.",
  401: "Votre session a expiré ou est invalide. Veuillez vous reconnecter.",
  403: "Vous n'avez pas les droits nécessaires pour cette action.",
  404: "Ressource introuvable.",
  409: "Conflit : l'action n'a pas pu être effectuée dans l'état actuel.",
  410: "Cette session a expiré.",
  422: "Certaines données saisies sont invalides.",
  429: "Trop de requêtes. Réessayez dans quelques instants.",
  502: "Le modèle d'IA est momentanément indisponible.",
  503: "Service non disponible ou non configuré.",
  504: "Le modèle d'IA met trop de temps à répondre. Réessayez.",
};

// Message lisible (français) pour l'interface. Le détail serveur (en anglais) est ajouté
// uniquement pour les cas où il aide l'utilisateur (409, 503).
export function humanMessage(error) {
  if (!(error instanceof ApiError)) return "Une erreur inattendue est survenue.";
  const base = BY_STATUS[error.status] ?? `Erreur serveur (${error.status}).`;
  if (error.status === 429 && error.retryAfter) {
    return `Trop de requêtes. Réessayez dans ${error.retryAfter} s.`;
  }
  if ((error.status === 409 || error.status === 503) && typeof error.detail === "string") {
    return `${base} (${error.detail})`;
  }
  return base;
}
