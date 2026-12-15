import { get, post, del } from "./http";

// Session anonyme : le token n'est renvoyé qu'UNE fois à la création (stocké haché côté serveur).
export const visitorApi = {
  createSession: () => post("/visitor/sessions", {}),
  getSession: (id, token) => get(`/visitor/sessions/${id}`, { auth: "visitor", visitorToken: token }),
  // Unified agent; the existing chat turn and history contract remains unchanged.
  chat: async (id, content, token, signal) => {
    const result = await post(`/agent/visitor/${id}/chat`, { content }, { auth: "visitor", visitorToken: token, signal });
    return { ...result.reply, agent_tool: result.tool, rag_sources: result.data?.sources ?? [] };
  },
  listMessages: (id, { limit = 100, offset = 0 } = {}, token) =>
    get(`/visitor/sessions/${id}/messages`, { query: { limit, offset }, auth: "visitor", visitorToken: token }),
  deleteSession: (id, token) => del(`/visitor/sessions/${id}`, { auth: "visitor", visitorToken: token }),
};
