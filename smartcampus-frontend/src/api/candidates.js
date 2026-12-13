import { get, post, patch, del } from "./http";

const A = { auth: "candidate" };

export const candidatesApi = {
  register: ({ email, display_name, password }) => post("/candidates/register", { email, display_name, password }),
  login: ({ email, password }) => post("/candidates/login", { email, password }), // -> { access_token, expires_at, user }
  me: () => get("/candidates/me", A),
  updateMe: (fields) => patch("/candidates/me", fields, A), // display_name, education_level, interests[], career_goal
  logout: () => post("/candidates/logout", undefined, A),
  changePassword: ({ current_password, new_password }) =>
    post("/candidates/change-password", { current_password, new_password }, { ...A, expire401: false }), // 401 = mauvais mot de passe actuel
  deleteMe: () => del("/candidates/me", A),
  resendVerification: () => post("/candidates/resend-verification", undefined, A), // 202, ou 503 si SMTP absent
  verifyEmail: (token) => post("/candidates/verify-email", { token }), // 204
};

export const conversationsApi = {
  // Rattache une conversation visiteur au compte. DEUX preuves requises : Bearer candidat + X-Visitor-Token.
  // Le consentement DOIT être true (sinon 422). 201 = créée, 200 = déjà rattachée (idempotent).
  claim: (visitor_session_id, visitorToken) =>
    post("/candidates/me/conversations/claim", { visitor_session_id, consent: true }, { ...A, visitorToken, expire401: false }),
  list: ({ limit = 20, offset = 0 } = {}) => get("/candidates/me/conversations", { ...A, query: { limit, offset } }),
  get: (id) => get(`/candidates/me/conversations/${id}`, A),
  messages: (id, { limit = 50, offset = 0 } = {}) =>
    get(`/candidates/me/conversations/${id}/messages`, { ...A, query: { limit, offset } }),
  remove: (id) => del(`/candidates/me/conversations/${id}`, A),
};
