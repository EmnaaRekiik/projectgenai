import { get, post, patch, del } from "./http";

const S = { auth: "staff" };

export const staffAuthApi = {
  login: ({ email, password }) => post("/auth/login", { email, password }),
  me: () => get("/auth/me", S),
  logout: () => post("/auth/logout", undefined, S),
  changePassword: ({ current_password, new_password }) =>
    post("/auth/change-password", { current_password, new_password }, { ...S, expire401: false }),
};

export const staffUsersApi = {
  list: () => get("/staff", S), // PLATFORM_ADMIN uniquement
  create: (payload) => post("/staff", payload, S),
  update: (id, payload) => patch(`/staff/${id}`, payload, S),
  deactivate: (id) => post(`/staff/${id}/deactivate`, undefined, S),
};

export const adminProgramsApi = {
  list: ({ institution_id, level, q, status, limit = 20, offset = 0 } = {}) =>
    get("/admin/programs", { ...S, query: { institution_id, level, q, status, limit, offset } }),
  get: (id) => get(`/admin/programs/${id}`, S),
  create: (payload) => post("/admin/programs", payload, S), // toujours créé en DRAFT
  update: (id, payload) => patch(`/admin/programs/${id}`, payload, S),
  archive: (id) => del(`/admin/programs/${id}`, S), // 204
};

// CRUD générique des détails : kind ∈ specializations | courses | admission-rules | tuition | payment-terms
export const adminDetailsApi = {
  list: (programId, kind, { limit = 100, offset = 0 } = {}) =>
    get(`/admin/programs/${programId}/${kind}`, { ...S, query: { limit, offset } }),
  create: (programId, kind, payload) => post(`/admin/programs/${programId}/${kind}`, payload, S),
  update: (programId, kind, itemId, payload) => patch(`/admin/programs/${programId}/${kind}/${itemId}`, payload, S),
  remove: (programId, kind, itemId) => del(`/admin/programs/${programId}/${kind}/${itemId}`, S),
};
