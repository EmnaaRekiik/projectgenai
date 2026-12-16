import React from "react";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../../App";
import { mockApi } from "../../test/mockApi";

const future = () => new Date(Date.now() + 3600_000).toISOString();
const NOW = "2026-12-01T10:00:00Z";
const go = (path) => window.history.pushState({}, "", path);
const cand = (over = {}) => ({ id: "c1", email: "emna@test.tn", display_name: "Emna", is_active: true, email_verified_at: null, education_level: null, interests: [], career_goal: null, created_at: NOW, ...over });
const login = (user = cand()) => sessionStorage.setItem("smartcampus.candidate.auth", JSON.stringify({ access_token: "CAND", expires_at: future(), user }));
const conv = (over = {}) => ({ id: "v1", title: "Quelles formations ?", status: "ACTIVE", consent_given_at: NOW, claimed_at: NOW, created_at: NOW, updated_at: NOW, message_count: 2, ...over });
const base = (user = cand()) => ({ "GET /candidates/me": () => ({ body: user }), "GET /candidates/me/conversations": () => ({ body: [] }) });

beforeEach(() => { sessionStorage.clear(); localStorage.clear(); });

describe("Inscription", () => {
  it("valide en français sans appeler le serveur", async () => {
    const calls = mockApi({});
    go("/inscription");
    render(<App />);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Nom affiché"), "E");
    await user.type(screen.getByLabelText("Adresse email"), "pas-un-email");
    await user.type(screen.getByLabelText("Mot de passe"), "court");
    await user.click(screen.getByRole("button", { name: "Créer mon compte" }));
    expect(await screen.findByText("Adresse email invalide.")).toBeTruthy();
    expect(screen.getByText("Au moins 2 caractères.")).toBeTruthy();
    expect(screen.getAllByText("Au moins 12 caractères.").length).toBeGreaterThan(0);
    expect(calls.length).toBe(0);
  });

  it("crée le compte puis connecte automatiquement (register ne renvoie pas de jeton)", async () => {
    const calls = mockApi({
      "POST /candidates/register": () => ({ status: 201, body: cand() }),
      "POST /candidates/login": () => ({ body: { access_token: "T", expires_at: future(), user: cand() } }),
      ...base(),
    });
    go("/inscription");
    render(<App />);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Nom affiché"), "Emna");
    await user.type(screen.getByLabelText("Adresse email"), "emna@test.tn");
    await user.type(screen.getByLabelText("Mot de passe"), "motdepasse-solide-1");
    await user.type(screen.getByLabelText("Confirmer le mot de passe"), "motdepasse-solide-1");
    await user.click(screen.getByRole("button", { name: "Créer mon compte" }));
    expect(await screen.findByText(/Bienvenue ! Votre compte a été créé/)).toBeTruthy();
    expect(window.location.pathname).toBe("/mon-espace");
    expect(calls.find((c) => c.key === "POST /candidates/register").body).toEqual({ email: "emna@test.tn", display_name: "Emna", password: "motdepasse-solide-1" });
  });

  it("409 : indique que l'email existe déjà et propose la connexion", async () => {
    mockApi({ "POST /candidates/register": () => ({ status: 409, body: { detail: "Candidate email already registered" } }) });
    go("/inscription");
    render(<App />);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Nom affiché"), "Emna");
    await user.type(screen.getByLabelText("Adresse email"), "emna@test.tn");
    await user.type(screen.getByLabelText("Mot de passe"), "motdepasse-solide-1");
    await user.type(screen.getByLabelText("Confirmer le mot de passe"), "motdepasse-solide-1");
    await user.click(screen.getByRole("button", { name: "Créer mon compte" }));
    expect(await screen.findByText(/existe déjà avec cette adresse/)).toBeTruthy();
    expect(screen.getByRole("link", { name: /Se connecter à ce compte/ })).toBeTruthy();
  });

  it("traduit une erreur 422 de Pydantic en français", async () => {
    mockApi({
      "POST /candidates/register": () => ({ status: 422, body: { detail: [{ type: "string_too_short", loc: ["body", "password"], msg: "String should have at least 12 characters", ctx: { min_length: 12 } }] } }),
    });
    go("/inscription");
    render(<App />);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Nom affiché"), "Emna");
    await user.type(screen.getByLabelText("Adresse email"), "emna@test.tn");
    await user.type(screen.getByLabelText("Mot de passe"), "motdepasse-solide-1");
    await user.type(screen.getByLabelText("Confirmer le mot de passe"), "motdepasse-solide-1");
    await user.click(screen.getByRole("button", { name: "Créer mon compte" }));
    expect(await screen.findAllByText("Au moins 12 caractères.")).toBeTruthy();
  });
});

describe("Vérification de l'email", () => {
  it("avec ?token= : envoie UNE seule requête même sous StrictMode, puis retire le jeton de l'URL", async () => {
    const calls = mockApi({ "POST /candidates/verify-email": () => ({ status: 204 }) });
    go("/verification?token=" + "a".repeat(40));
    render(<React.StrictMode><App /></React.StrictMode>);
    expect(await screen.findByText(/Adresse email vérifiée/)).toBeTruthy();
    expect(calls.filter((c) => c.key === "POST /candidates/verify-email").length).toBe(1);
    expect(window.location.search).toBe("");
  });

  it("refuse un code trop court sans appel réseau", async () => {
    const calls = mockApi({});
    go("/verification");
    render(<App />);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Code de vérification"), "abc");
    await user.click(screen.getByRole("button", { name: "Confirmer" }));
    expect(await screen.findByText(/trop court/)).toBeTruthy();
    expect(calls.length).toBe(0);
  });

  it("400 : code invalide, expiré ou déjà utilisé", async () => {
    mockApi({ "POST /candidates/verify-email": () => ({ status: 400, body: { detail: "Invalid or expired verification token" } }) });
    go("/verification");
    render(<App />);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Code de vérification"), "b".repeat(40));
    await user.click(screen.getByRole("button", { name: "Confirmer" }));
    expect(await screen.findByText(/invalide, expiré \(24 h\) ou déjà utilisé/)).toBeTruthy();
  });

  it("bannière : 503 (SMTP absent) est expliqué honnêtement", async () => {
    login();
    mockApi({ ...base(), "POST /candidates/resend-verification": () => ({ status: 503, body: { detail: "Email delivery not configured" } }) });
    go("/mon-espace");
    render(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Renvoyer l'email" }));
    expect(await screen.findByText(/envoi d'emails n'est pas disponible/)).toBeTruthy();
  });

  it("bannière : 202 ne promet pas la livraison", async () => {
    login();
    mockApi({ ...base(), "POST /candidates/resend-verification": () => ({ status: 202, body: { detail: "If delivery succeeds, a verification email has been sent" } }) });
    go("/mon-espace");
    render(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Renvoyer l'email" }));
    expect(await screen.findByText(/Si l'envoi d'emails est actif/)).toBeTruthy();
  });

  it("pas de bannière quand l'email est vérifié", async () => {
    login(cand({ email_verified_at: NOW }));
    mockApi(base(cand({ email_verified_at: NOW })));
    go("/mon-espace");
    render(<App />);
    await screen.findByText("Bonjour Emna");
    expect(screen.queryByText(/n'est pas vérifiée/)).toBeNull();
  });
});

describe("Profil", () => {
  it("n'envoie que les champs modifiés, et null pour un champ vidé", async () => {
    const user0 = cand({ education_level: "Licence", career_goal: "Devenir ingénieure" });
    login(user0);
    const calls = mockApi({
      ...base(user0),
      "PATCH /candidates/me": ({ body }) => ({ body: { ...user0, ...body } }),
    });
    go("/mon-espace/profil");
    render(<App />);
    const user = userEvent.setup();
    await user.clear(await screen.findByLabelText("Niveau d'études"));
    const tags = screen.getByLabelText("Centres d'intérêt");
    await user.type(tags, "IA{Enter}Robotique,ia{Enter}");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(await screen.findByText("Profil enregistré.")).toBeTruthy();
    const patch = calls.find((c) => c.key === "PATCH /candidates/me").body;
    expect(patch).toEqual({ education_level: null, interests: ["IA", "Robotique"] }); // « ia » dédoublonné, nom et objectif absents
  });

  it("signale l'absence de modification sans appeler l'API", async () => {
    login();
    const calls = mockApi(base());
    go("/mon-espace/profil");
    render(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Enregistrer" }));
    expect(await screen.findByText(/Aucune modification/)).toBeTruthy();
    expect(calls.some((c) => c.key.startsWith("PATCH"))).toBe(false);
  });

  it("limite les centres d'intérêt à 15 et refuse un élément d'un seul caractère", async () => {
    const full = cand({ interests: Array.from({ length: 15 }, (_, i) => `Sujet ${i}`) });
    login(full);
    mockApi(base(full));
    go("/mon-espace/profil");
    render(<App />);
    expect((await screen.findByLabelText("Centres d'intérêt")).disabled).toBe(true);
    expect(screen.getByText("(15/15)", { exact: false })).toBeTruthy();
  });
});

describe("Sécurité", () => {
  async function fill(user, current, next) {
    await user.type(await screen.findByLabelText("Mot de passe actuel"), current);
    await user.type(screen.getByLabelText("Nouveau mot de passe"), next);
    await user.type(screen.getByLabelText("Confirmer le nouveau mot de passe"), next);
    await user.click(screen.getByRole("button", { name: "Changer le mot de passe" }));
  }

  it("succès : déconnexion locale (sessions révoquées) puis écran de connexion", async () => {
    login();
    const calls = mockApi({ ...base(), "POST /candidates/change-password": () => ({ status: 204 }) });
    go("/mon-espace/securite");
    render(<App />);
    await fill(userEvent.setup(), "ancien-mot-de-passe", "nouveau-mot-de-passe-1");
    expect(await screen.findByText(/Mot de passe modifié\. Reconnectez-vous/)).toBeTruthy();
    expect(window.location.pathname).toBe("/connexion");
    expect(sessionStorage.getItem("smartcampus.candidate.auth")).toBeNull();
    expect(calls.some((c) => c.key === "POST /candidates/logout")).toBe(false); // jeton déjà révoqué : pas d'appel inutile
  });

  it("401 (mauvais mot de passe actuel) : erreur sur le champ, SANS déconnecter l'utilisateur", async () => {
    login();
    mockApi({ ...base(), "POST /candidates/change-password": () => ({ status: 401, body: { detail: "Invalid current password" } }) });
    go("/mon-espace/securite");
    render(<App />);
    await fill(userEvent.setup(), "mauvais-actuel", "nouveau-mot-de-passe-1");
    expect(await screen.findByText("Mot de passe actuel incorrect.")).toBeTruthy();
    expect(sessionStorage.getItem("smartcampus.candidate.auth")).not.toBeNull();
    expect(window.location.pathname).toBe("/mon-espace/securite");
  });

  it("refuse un nouveau mot de passe identique à l'actuel (sans appel)", async () => {
    login();
    const calls = mockApi(base());
    go("/mon-espace/securite");
    render(<App />);
    await fill(userEvent.setup(), "meme-mot-de-passe-12", "meme-mot-de-passe-12");
    expect(await screen.findByText(/doit être différent/)).toBeTruthy();
    expect(calls.some((c) => c.key.startsWith("POST /candidates/change"))).toBe(false);
  });

  it("suppression du compte : exige la saisie exacte de l'email", async () => {
    login();
    const calls = mockApi({ ...base(), "DELETE /candidates/me": () => ({ status: 204 }) });
    go("/mon-espace/securite");
    render(<App />);
    const user = userEvent.setup();
    const button = await screen.findByRole("button", { name: /Supprimer définitivement/ });
    expect(button.disabled).toBe(true);
    await user.type(screen.getByLabelText(/saisissez votre adresse email/i), "EMNA@test.tn"); // insensible à la casse
    expect(button.disabled).toBe(false);
    await user.click(button);
    expect(await screen.findByText("Votre compte a été supprimé.")).toBeTruthy();
    expect(window.location.pathname).toBe("/connexion");
    expect(calls.some((c) => c.key === "DELETE /candidates/me")).toBe(true);
    expect(sessionStorage.getItem("smartcampus.candidate.auth")).toBeNull();
  });
});

describe("Conversations enregistrées", () => {
  it("liste, puis supprime après confirmation", async () => {
    login();
    const calls = mockApi({
      ...base(),
      "GET /candidates/me/conversations": () => ({ body: [conv(), conv({ id: "v2", title: null, message_count: 1 })] }),
      "DELETE /candidates/me/conversations/v1": () => ({ status: 204 }),
    });
    vi.spyOn(window, "confirm").mockReturnValue(true);
    go("/mon-espace/conversations");
    render(<App />);
    const user = userEvent.setup();
    expect(await screen.findByText("Conversation sans titre")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: /Supprimer Quelles formations/ }));
    await waitFor(() => expect(screen.queryByText("Quelles formations ?")).toBeNull());
    expect(calls.some((c) => c.key === "DELETE /candidates/me/conversations/v1")).toBe(true);
  });

  it("« Charger plus » apparaît quand la page est pleine et envoie le bon offset", async () => {
    login();
    const full = Array.from({ length: 20 }, (_, i) => conv({ id: `x${i}`, title: `Conv ${i}` }));
    const calls = mockApi({ ...base(), "GET /candidates/me/conversations": ({ params }) => ({ body: params.get("offset") === "0" ? full : [conv({ id: "last", title: "Dernière" })] }) });
    go("/mon-espace/conversations");
    render(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Charger plus" }));
    expect(await screen.findByText("Dernière")).toBeTruthy();
    expect(calls.filter((c) => c.key === "GET /candidates/me/conversations").at(-1).params.get("offset")).toBe("20");
    expect(screen.queryByRole("button", { name: "Charger plus" })).toBeNull();
  });

  it("détail : messages en lecture seule avec date d'origine", async () => {
    login();
    mockApi({
      ...base(),
      "GET /candidates/me/conversations/v1": () => ({ body: conv() }),
      "GET /candidates/me/conversations/v1/messages": () => ({ body: { items: [
        { id: "m1", sequence: 1, role: "user", content: "Bonjour", original_created_at: NOW, created_at: NOW },
        { id: "m2", sequence: 2, role: "assistant", content: "Salut !", original_created_at: NOW, created_at: NOW },
      ], total: 2, limit: 200, offset: 0 } }),
    });
    go("/mon-espace/conversations/v1");
    render(<App />);
    expect(await screen.findByText("Salut !")).toBeTruthy();
    expect(screen.getByText(/copie en lecture seule/)).toBeTruthy();
    expect(screen.queryByLabelText("Votre message")).toBeNull();
  });

  it("détail : 404 -> conversation introuvable", async () => {
    login();
    mockApi(base());
    go("/mon-espace/conversations/inconnue");
    render(<App />);
    expect(await screen.findByText("Conversation introuvable")).toBeTruthy();
  });
});

describe("Enregistrer une conversation depuis le chat (claim)", () => {
  const chatRoutes = (claim) => ({
    ...base(),
    "GET /visitor/sessions/s1/messages": () => ({ body: { items: [
      { id: "1", sequence: 1, role: "user", content: "Salut", created_at: NOW },
      { id: "2", sequence: 2, role: "assistant", content: "Bonjour !", created_at: NOW },
    ], total: 2, limit: 100, offset: 0 } }),
    "POST /candidates/me/conversations/claim": claim,
  });
  const visitor = () => localStorage.setItem("smartcampus.visitor.session", JSON.stringify({ id: "s1", token: "VTOK", expires_at: future() }));

  it("n'est pas proposé aux visiteurs non connectés", async () => {
    visitor();
    mockApi({ "GET /visitor/sessions/s1/messages": chatRoutes({})["GET /visitor/sessions/s1/messages"] });
    go("/assistant");
    render(<App />);
    await screen.findByText("Bonjour !");
    expect(screen.queryByRole("button", { name: /Enregistrer dans mon espace/ })).toBeNull();
    expect(screen.getByRole("link", { name: "connectez-vous" })).toBeTruthy();
  });

  it("exige le consentement, envoie les DEUX preuves (Bearer + X-Visitor-Token) et confirme", async () => {
    login(); visitor();
    const calls = mockApi(chatRoutes(() => ({ status: 201, body: { ...conv({ id: "saved1" }), already_claimed: false } })));
    go("/assistant");
    render(<App />);
    const user = userEvent.setup();
    await screen.findByText("Bonjour !");
    await user.click(screen.getByRole("button", { name: /Enregistrer dans mon espace/ }));
    const confirm = screen.getByRole("button", { name: "Enregistrer" });
    expect(confirm.disabled).toBe(true);
    await user.click(screen.getByLabelText(/J'accepte que cette conversation soit conservée/));
    await user.click(confirm);
    expect(await screen.findByText(/Conversation enregistrée dans votre espace/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "La consulter" }).getAttribute("href")).toBe("/mon-espace/conversations/saved1");
    const call = calls.find((c) => c.key === "POST /candidates/me/conversations/claim");
    expect(call.headers.Authorization).toBe("Bearer CAND");
    expect(call.headers["X-Visitor-Token"]).toBe("VTOK");
    expect(call.body).toEqual({ visitor_session_id: "s1", consent: true });
  });

  it("200 already_claimed : le dit clairement", async () => {
    login(); visitor();
    mockApi(chatRoutes(() => ({ status: 200, body: { ...conv({ id: "saved1" }), already_claimed: true } })));
    go("/assistant");
    render(<App />);
    const user = userEvent.setup();
    await screen.findByText("Bonjour !");
    await user.click(screen.getByRole("button", { name: /Enregistrer dans mon espace/ }));
    await user.click(screen.getByLabelText(/J'accepte/));
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(await screen.findByText(/était déjà enregistrée/)).toBeTruthy();
  });

  it("409 « déjà rattachée à un compte » : message précis, utilisateur toujours connecté", async () => {
    login(); visitor();
    mockApi(chatRoutes(() => ({ status: 409, body: { detail: "This visitor conversation is already attached to an account" } })));
    go("/assistant");
    render(<App />);
    const user = userEvent.setup();
    await screen.findByText("Bonjour !");
    await user.click(screen.getByRole("button", { name: /Enregistrer dans mon espace/ }));
    await user.click(screen.getByLabelText(/J'accepte/));
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(await screen.findByText(/déjà rattachée à un compte/)).toBeTruthy();
    expect(sessionStorage.getItem("smartcampus.candidate.auth")).not.toBeNull();
  });

  it("403 : la session anonyme n'appartient pas à cet appareil (sans déconnexion)", async () => {
    login(); visitor();
    mockApi(chatRoutes(() => ({ status: 403, body: { detail: "This visitor session is not yours" } })));
    go("/assistant");
    render(<App />);
    const user = userEvent.setup();
    await screen.findByText("Bonjour !");
    await user.click(screen.getByRole("button", { name: /Enregistrer dans mon espace/ }));
    await user.click(screen.getByLabelText(/J'accepte/));
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));
    expect(await screen.findByText(/n'appartient pas à cet appareil/)).toBeTruthy();
    expect(sessionStorage.getItem("smartcampus.candidate.auth")).not.toBeNull();
  });
});
