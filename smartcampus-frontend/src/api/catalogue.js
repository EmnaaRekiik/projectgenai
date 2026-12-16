import { get } from "./http";

// ---- Routes PUBLIQUES : uniquement données publiées + vérifiées + valides à la date du jour ----

export const health = {
  live: (signal) => get("/health/live", { signal }),
  ready: (signal) => get("/health/ready", { signal }),
};

export const institutionsApi = {
  list: (signal) => get("/institutions", { signal }),
  get: (id, signal) => get(`/institutions/${id}`, { signal }),
};

export const programsApi = {
  // Réponse paginée : { items, total, limit, offset }
  list: ({ institution_id, level, q, limit = 20, offset = 0 } = {}, signal) =>
    get("/programs", { query: { institution_id, level, q, limit, offset }, signal }),
  get: (id, signal) => get(`/programs/${id}`, { signal }),
};

// Familles de détails d'un programme : mêmes opérations de lecture publique.
export const DETAIL_KINDS = {
  specializations: "specializations",
  courses: "courses",
  admissionRules: "admission-rules",
  tuition: "tuition",
  paymentTerms: "payment-terms",
};

export const programDetailsApi = {
  list: (programId, kind, { limit = 100, offset = 0 } = {}, signal) =>
    get(`/programs/${programId}/${kind}`, { query: { limit, offset }, signal }),
};
