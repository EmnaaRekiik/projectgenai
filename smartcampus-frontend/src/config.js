// Configuration centrale du frontend.
export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
export const API_PREFIX = "/api/v1";

// Délai maximal d'attente d'une réponse du modèle côté navigateur.
// Doit rester SUPÉRIEUR à LLM_TIMEOUT_SECONDS du backend (45 s par défaut, 180 s avec un modèle local lent),
// sinon le navigateur abandonne avant le serveur. Surcharge possible : VITE_CHAT_TIMEOUT_MS.
export const CHAT_TIMEOUT_MS = Number(import.meta.env.VITE_CHAT_TIMEOUT_MS) || 200_000;

// Limites du backend (docs/API_CONTRACT.md) — réutilisées pour valider côté client.
export const LIMITS = {
  messageMaxChars: 4000,      // UserMessageCreate.content
  passwordMinChars: 12,       // CandidateRegister / PasswordChange
  displayNameMin: 2,
  displayNameMax: 120,
  interestsMax: 15,
  pageSizeDefault: 20,
};

export const PROGRAM_LEVELS = {
  LICENCE: "Licence",
  PREPARATORY: "Cycle préparatoire",
  ENGINEERING: "Ingénieur",
  OTHER: "Autre",
};
