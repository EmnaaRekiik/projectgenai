import { get, post, del } from "./http";

// Session anonyme : le token n'est renvoyé qu'UNE fois à la création (stocké haché côté serveur).
export const visitorApi = {
  createSession: () => post("/visitor/sessions", {}),
  getSession: (id, token) => get(`/visitor/sessions/${id}`, { auth: "visitor", visitorToken: token }),
  // Envoie un message au LLM : le serveur enregistre user + assistant (201 -> ModelReply).
  chat: (id, content, token, signal) =>
    post(`/visitor/sessions/${id}/chat`, { content }, { auth: "visitor", visitorToken: token, signal }),
  listMessages: (id, { limit = 100, offset = 0 } = {}, token) =>
    get(`/visitor/sessions/${id}/messages`, { query: { limit, offset }, auth: "visitor", visitorToken: token }),
  deleteSession: (id, token) => del(`/visitor/sessions/${id}`, { auth: "visitor", visitorToken: token }),
};
