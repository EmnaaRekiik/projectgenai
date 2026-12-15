import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../../App";
import { mockApi } from "../../test/mockApi";

const future = () => new Date(Date.now() + 3600_000).toISOString();
const NOW = "2026-12-01T10:00:00Z";
const go = (path) => window.history.pushState({}, "", path);
const sessionOut = (id = "s1") => ({ id, token: `tok-${id}`, created_at: NOW, expires_at: future(), last_activity_at: NOW });
const msg = (id, sequence, role, content) => ({ id, sequence, role, content, created_at: NOW });
const modelReply = (id, q, a, extra = {}) => ({
  session_id: id,
  user_message: msg(`u-${q}`, 1, "user", q),
  assistant_message: msg(`a-${q}`, 2, "assistant", a),
  model: "qwen3.5:4b",
  truncated_history: false,
  catalogue_sources: [],
  ...extra,
});
const agentReply = (id, q, a, extra = {}) => ({
  reply: modelReply(id, q, a, extra), tool: "ask_official_documents", status: "answered",
  data: {}, action: null, planner_fallback: false, demo: false,
});
const storeSession = (id = "s1") =>
  localStorage.setItem("smartcampus.visitor.session", JSON.stringify({ id, token: `tok-${id}`, expires_at: future() }));

beforeEach(() => { sessionStorage.clear(); localStorage.clear(); });
const type = async (text) => {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("Votre message"), text);
  return user;
};

describe("Chat : démarrage", () => {
  it("n'appelle pas le serveur tant que le visiteur n'écrit rien (session paresseuse)", async () => {
    const calls = mockApi({});
    go("/assistant");
    render(<App />);
    expect(await screen.findByText(/Comment puis-je vous aider/)).toBeTruthy();
    expect(screen.getByText(/il peut se tromper/)).toBeTruthy();
    expect(calls.length).toBe(0);
  });

  it("crée la session au premier message, la mémorise et envoie le jeton visiteur", async () => {
    const calls = mockApi({
      "POST /visitor/sessions": () => ({ status: 201, body: sessionOut() }),
      "POST /agent/visitor/s1/chat": () => ({
        status: 201,
        body: agentReply("s1", "Bonjour", "Salut ! Quel est votre niveau ?", {
          catalogue_sources: [
            { title: "Licence Info", url: "https://iit.example/info" },
            { title: "Piège", url: "javascript:alert(1)" },
          ],
        }),
      }),
    });
    go("/assistant");
    render(<App />);
    const user = await type("Bonjour");
    await user.keyboard("{Enter}");

    expect(await screen.findByText("Salut ! Quel est votre niveau ?")).toBeTruthy();
    expect(screen.getByText("Bonjour")).toBeTruthy();
    const chatCall = calls.find((c) => c.key === "POST /agent/visitor/s1/chat");
    expect(chatCall.headers["X-Visitor-Token"]).toBe("tok-s1");
    expect(chatCall.body).toEqual({ content: "Bonjour" });
    expect(JSON.parse(localStorage.getItem("smartcampus.visitor.session")).id).toBe("s1");
    // Sources : seul le lien https est affiché
    expect(screen.getByText(/Données du catalogue fournies à l'assistant \(1\)/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Licence Info" }).href).toBe("https://iit.example/info");
    expect(screen.queryByText("Piège")).toBeNull();
  });

  it("Maj+Entrée ajoute une ligne sans envoyer ; les réponses arabes utilisent dir=auto", async () => {
    const calls = mockApi({
      "POST /visitor/sessions": () => ({ status: 201, body: sessionOut() }),
      "POST /agent/visitor/s1/chat": () => ({ status: 201, body: agentReply("s1", "a\nb", "مرحبا بك") }),
    });
    go("/assistant");
    render(<App />);
    const user = await type("a");
    await user.keyboard("{Shift>}{Enter}{/Shift}b");
    expect(calls.length).toBe(0);
    await user.keyboard("{Enter}");
    const arabic = await screen.findByText("مرحبا بك");
    expect(arabic.getAttribute("dir")).toBe("auto");
    expect(calls.find((c) => c.key.endsWith("/chat")).body.content).toBe("a\nb");
  });

  it("une suggestion envoie directement la question", async () => {
    const calls = mockApi({
      "POST /visitor/sessions": () => ({ status: 201, body: sessionOut() }),
      "POST /agent/visitor/s1/chat": ({ body }) => ({ status: 201, body: agentReply("s1", body.content, "Voici nos formations.") }),
    });
    go("/assistant");
    render(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /Quelles formations proposez-vous/ }));
    expect(await screen.findByText("Voici nos formations.")).toBeTruthy();
    expect(calls.filter((c) => c.key === "POST /visitor/sessions").length).toBe(1);
  });
});

describe("Chat : reprise de conversation", () => {
  it("recharge l'historique depuis le serveur avec le jeton stocké", async () => {
    storeSession();
    const calls = mockApi({
      "GET /visitor/sessions/s1/messages": () => ({ body: { items: [msg("1", 1, "user", "Salut"), msg("2", 2, "assistant", "Bonjour !")], total: 2, limit: 100, offset: 0 } }),
    });
    go("/assistant");
    render(<App />);
    expect(await screen.findByText("Bonjour !")).toBeTruthy();
    expect(calls[0].headers["X-Visitor-Token"]).toBe("tok-s1");
    expect(screen.getByText(/supprimée automatiquement le/)).toBeTruthy();
  });

  it("oublie une session que le serveur a purgée (404) et le dit", async () => {
    storeSession();
    mockApi({ "GET /visitor/sessions/s1/messages": () => ({ status: 404, body: { detail: "Session not found" } }) });
    go("/assistant");
    render(<App />);
    expect(await screen.findByText(/a expiré ou n'est plus disponible/)).toBeTruthy();
    expect(localStorage.getItem("smartcampus.visitor.session")).toBeNull();
  });

  it("ignore sans appel réseau une session déjà expirée localement", async () => {
    localStorage.setItem("smartcampus.visitor.session", JSON.stringify({ id: "s1", token: "t", expires_at: new Date(Date.now() - 1000).toISOString() }));
    const calls = mockApi({});
    go("/assistant");
    render(<App />);
    await screen.findByText(/Comment puis-je vous aider/);
    expect(calls.length).toBe(0);
  });
});

describe("Chat : erreurs du modèle", () => {
  function setup(chatHandler, extra = {}) {
    storeSession();
    return mockApi({
      "GET /visitor/sessions/s1/messages": () => ({ body: { items: [msg("1", 1, "user", "Salut"), msg("2", 2, "assistant", "Bonjour !")], total: 2, limit: 100, offset: 0 } }),
      "POST /agent/visitor/s1/chat": chatHandler,
      ...extra,
    });
  }

  it("504 : garde le message, propose Réessayer, puis réussit sans doublon", async () => {
    let n = 0;
    setup(() => (++n === 1 ? { status: 504, body: { detail: "Language model timed out" } } : { status: 201, body: agentReply("s1", "Question", "Réponse enfin") }));
    go("/assistant");
    render(<App />);
    await screen.findByText("Bonjour !");
    const user = await type("Question");
    await user.keyboard("{Enter}");
    expect(await screen.findByText(/mis trop de temps à répondre/)).toBeTruthy();
    expect(screen.getByText(/Non envoyé/)).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Réessayer" }));
    expect(await screen.findByText("Réponse enfin")).toBeTruthy();
    expect(screen.getAllByText("Question").length).toBe(1);
    expect(screen.queryByText(/Non envoyé/)).toBeNull();
  });

  it("503 : explique que l'IA n'est pas configurée", async () => {
    setup(() => ({ status: 503, body: { detail: "LLM is not configured on the server" } }));
    go("/assistant");
    render(<App />);
    await screen.findByText("Bonjour !");
    const user = await type("Hello");
    await user.keyboard("{Enter}");
    expect(await screen.findByText(/n'est pas configuré sur ce serveur/)).toBeTruthy();
  });

  it("409 « réponse en cours » : propose de réessayer, pas de nouvelle conversation", async () => {
    setup(() => ({ status: 409, body: { detail: "Another chat response is in progress" } }));
    go("/assistant");
    render(<App />);
    await screen.findByText("Bonjour !");
    const user = await type("Hello");
    await user.keyboard("{Enter}");
    expect(await screen.findByText(/déjà en cours de génération/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Nouvelle conversation et renvoyer/ })).toBeNull();
  });

  it("409 limite atteinte : nouvelle conversation + renvoi du message sur une nouvelle session", async () => {
    const calls = setup(() => ({ status: 409, body: { detail: "Not enough space for a full chat turn" } }), {
      "DELETE /visitor/sessions/s1": () => ({ status: 204 }),
      "POST /visitor/sessions": () => ({ status: 201, body: sessionOut("s2") }),
      "POST /agent/visitor/s2/chat": () => ({ status: 201, body: agentReply("s2", "Hello", "Bienvenue dans la nouvelle conversation") }),
    });
    go("/assistant");
    render(<App />);
    await screen.findByText("Bonjour !");
    const user = await type("Hello");
    await user.keyboard("{Enter}");
    await user.click(await screen.findByRole("button", { name: /Nouvelle conversation et renvoyer mon message/ }));
    expect(await screen.findByText("Bienvenue dans la nouvelle conversation")).toBeTruthy();
    expect(screen.queryByText("Bonjour !")).toBeNull(); // ancien historique effacé
    expect(calls.some((c) => c.key === "DELETE /visitor/sessions/s1")).toBe(true);
    expect(JSON.parse(localStorage.getItem("smartcampus.visitor.session")).id).toBe("s2");
  });

  it("410 : session expirée -> proposition de redémarrer", async () => {
    setup(() => ({ status: 410, body: { detail: "Session expired" } }));
    go("/assistant");
    render(<App />);
    await screen.findByText("Bonjour !");
    const user = await type("Hello");
    await user.keyboard("{Enter}");
    expect(await screen.findByText(/n'est plus disponible/)).toBeTruthy();
    expect(screen.getByRole("button", { name: /Nouvelle conversation et renvoyer/ })).toBeTruthy();
  });

  it("429 à la création de session : affiche le délai Retry-After", async () => {
    mockApi({ "POST /visitor/sessions": () => ({ status: 429, body: { detail: "Too many" }, headers: { "Retry-After": "42" } }) });
    go("/assistant");
    render(<App />);
    const user = await type("Hello");
    await user.keyboard("{Enter}");
    expect(await screen.findByText(/Réessayez dans 42 s/)).toBeTruthy();
  });

  it("coupure réseau pendant la réponse : resynchronise et récupère un tour déjà traité", async () => {
    let listCalls = 0;
    storeSession();
    mockApi({
      "GET /visitor/sessions/s1/messages": () => {
        listCalls += 1;
        return listCalls === 1
          ? { body: { items: [msg("1", 1, "user", "Salut"), msg("2", 2, "assistant", "Bonjour !")], total: 2, limit: 100, offset: 0 } }
          : { body: { items: [msg("1", 1, "user", "Salut"), msg("2", 2, "assistant", "Bonjour !"), msg("3", 3, "user", "Question"), msg("4", 4, "assistant", "Réponse récupérée")], total: 4, limit: 100, offset: 0 } };
      },
      "POST /agent/visitor/s1/chat": () => ({ networkError: true }),
    });
    go("/assistant");
    render(<App />);
    await screen.findByText("Bonjour !");
    const user = await type("Question");
    await user.keyboard("{Enter}");
    expect(await screen.findByText("Réponse récupérée")).toBeTruthy();
    expect(screen.getByText(/avait bien été traité/)).toBeTruthy();
    expect(screen.queryByText(/Non envoyé/)).toBeNull();
  });

  it("coupure réseau sans tour enregistré : le message reste en échec et réessayable", async () => {
    storeSession();
    mockApi({
      "GET /visitor/sessions/s1/messages": () => ({ body: { items: [msg("1", 1, "user", "Salut"), msg("2", 2, "assistant", "Bonjour !")], total: 2, limit: 100, offset: 0 } }),
      "POST /agent/visitor/s1/chat": () => ({ networkError: true }),
    });
    go("/assistant");
    render(<App />);
    await screen.findByText("Bonjour !");
    const user = await type("Question");
    await user.keyboard("{Enter}");
    expect(await screen.findByText(/Connexion au serveur impossible/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Réessayer" })).toBeTruthy();
  });
});

describe("Chat : nouvelle conversation", () => {
  it("après confirmation, supprime la session côté serveur et vide l'écran", async () => {
    storeSession();
    const calls = mockApi({
      "GET /visitor/sessions/s1/messages": () => ({ body: { items: [msg("1", 1, "user", "Salut"), msg("2", 2, "assistant", "Bonjour !")], total: 2, limit: 100, offset: 0 } }),
      "DELETE /visitor/sessions/s1": () => ({ status: 204 }),
    });
    vi.spyOn(window, "confirm").mockReturnValue(true);
    go("/assistant");
    render(<App />);
    await screen.findByText("Bonjour !");
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Nouvelle conversation" }));
    expect(await screen.findByText(/Comment puis-je vous aider/)).toBeTruthy();
    expect(calls.some((c) => c.key === "DELETE /visitor/sessions/s1")).toBe(true);
    expect(localStorage.getItem("smartcampus.visitor.session")).toBeNull();
  });

  it("ne fait rien si l'utilisateur annule la confirmation", async () => {
    storeSession();
    const calls = mockApi({
      "GET /visitor/sessions/s1/messages": () => ({ body: { items: [msg("1", 1, "user", "Salut"), msg("2", 2, "assistant", "Bonjour !")], total: 2, limit: 100, offset: 0 } }),
    });
    vi.spyOn(window, "confirm").mockReturnValue(false);
    go("/assistant");
    render(<App />);
    await screen.findByText("Bonjour !");
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Nouvelle conversation" }));
    expect(screen.getByText("Bonjour !")).toBeTruthy();
    expect(calls.some((c) => c.key.startsWith("DELETE"))).toBe(false);
  });
});

describe("Accueil -> assistant", () => {
  it("envoie une seule fois le message écrit sur l'accueil, en derja", async () => {
    const calls = mockApi({
      "POST /visitor/sessions": () => ({ status: 201, body: sessionOut() }),
      "POST /agent/visitor/s1/chat": () => ({
        status: 201,
        body: agentReply("s1", "عندي باك علوم", "مرحبا ! شنوة تحب تقرا ؟"),
      }),
    });
    go("/");
    render(<App />);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Votre premier message"), "عندي باك علوم");
    await user.click(screen.getByRole("button", { name: "Envoyer à l'assistant" }));

    expect(await screen.findByText("مرحبا ! شنوة تحب تقرا ؟")).toBeTruthy();
    const chatCalls = calls.filter((c) => c.key === "POST /agent/visitor/s1/chat");
    expect(chatCalls.length).toBe(1);
    expect(chatCalls[0].body).toEqual({ content: "عندي باك علوم" });
    expect(window.location.pathname).toBe("/assistant");
  });

  it("ouvre l'assistant sans rien envoyer si le champ est vide", async () => {
    const calls = mockApi({});
    go("/");
    render(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Ouvrir l'assistant" }));
    expect(await screen.findByText(/Comment puis-je vous aider/)).toBeTruthy();
    expect(calls.length).toBe(0);
  });
});
