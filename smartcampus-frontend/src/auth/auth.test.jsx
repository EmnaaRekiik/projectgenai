import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../App";

import { mockApi } from "../test/mockApi";

const future = () => new Date(Date.now() + 3600_000).toISOString();
const candidate = { id: "1", email: "a@b.tn", display_name: "Emna Test", email_verified_at: null, interests: [] };
const staff = (role) => ({ id: "2", email: "s@iit.tn", display_name: "Sami Staff", role, institution_id: null, is_active: true });

beforeEach(() => {
  sessionStorage.clear();
  localStorage.clear();
});
const go = (path) => window.history.pushState({}, "", path);

describe("Authentification candidat", () => {
  it("redirige vers /connexion si non connecté", async () => {
    mockApi({});
    go("/mon-espace");
    render(<App />);
    expect(await screen.findByRole("heading", { name: /connexion candidat/i })).toBeTruthy();
    expect(window.location.pathname).toBe("/connexion");
  });

  it("connecte, stocke le jeton et revient sur la page demandée", async () => {
    const calls = mockApi({
      "POST /candidates/login": () => ({ body: { access_token: "tok123", expires_at: future(), user: candidate } }),
    });
    go("/mon-espace");
    render(<App />);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText(/adresse email/i), "a@b.tn");
    await user.type(screen.getByLabelText(/mot de passe/i), "motdepasse-ok-123");
    await user.click(screen.getByRole("button", { name: /se connecter/i }));
    expect(await screen.findByText(/Bonjour Emna Test/)).toBeTruthy();
    expect(window.location.pathname).toBe("/mon-espace");
    expect(JSON.parse(sessionStorage.getItem("smartcampus.candidate.auth")).access_token).toBe("tok123");
    expect(calls.some((c) => c.key === "POST /candidates/login")).toBe(true);
    // Avertissement honnête : email non vérifié
    expect(screen.getByText(/adresse email n'est pas vérifiée/i)).toBeTruthy();
  });

  it("explique le verrouillage après un 401 de connexion", async () => {
    mockApi({ "POST /candidates/login": () => ({ status: 401, body: { detail: "Invalid login credentials" } }) });
    go("/connexion");
    render(<App />);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText(/adresse email/i), "a@b.tn");
    await user.type(screen.getByLabelText(/mot de passe/i), "mauvais");
    await user.click(screen.getByRole("button", { name: /se connecter/i }));
    expect(await screen.findByText(/verrouillé 15 minutes/i)).toBeTruthy();
  });

  it("déconnecte et prévient quand le jeton stocké est rejeté (401)", async () => {
    sessionStorage.setItem(
      "smartcampus.candidate.auth",
      JSON.stringify({ access_token: "old", expires_at: future(), user: candidate })
    );
    mockApi({ "GET /candidates/me": () => ({ status: 401, body: { detail: "expired" } }) });
    go("/mon-espace");
    render(<App />);
    expect(await screen.findByText(/session a expiré/i)).toBeTruthy();
    expect(sessionStorage.getItem("smartcampus.candidate.auth")).toBeNull();
  });

  it("ignore un jeton déjà expiré localement sans appeler le serveur", async () => {
    sessionStorage.setItem(
      "smartcampus.candidate.auth",
      JSON.stringify({ access_token: "old", expires_at: new Date(Date.now() - 1000).toISOString(), user: candidate })
    );
    const calls = mockApi({});
    go("/mon-espace");
    render(<App />);
    await screen.findByRole("heading", { name: /connexion candidat/i });
    expect(calls.length).toBe(0);
  });
});

describe("Back-office staff", () => {
  function stored(role) {
    sessionStorage.setItem(
      "smartcampus.staff.auth",
      JSON.stringify({ access_token: "st", expires_at: future(), user: staff(role) })
    );
    mockApi({ "GET /auth/me": () => ({ body: staff(role) }) });
  }

  it("envoie un Bearer staff (et jamais le jeton candidat)", async () => {
    sessionStorage.setItem(
      "smartcampus.candidate.auth",
      JSON.stringify({ access_token: "CAND", expires_at: future(), user: candidate })
    );
    sessionStorage.setItem(
      "smartcampus.staff.auth",
      JSON.stringify({ access_token: "STAFF", expires_at: future(), user: staff("PLATFORM_ADMIN") })
    );
    const calls = mockApi({
      "GET /auth/me": () => ({ body: staff("PLATFORM_ADMIN") }),
      "GET /candidates/me": () => ({ body: candidate }),
    });
    go("/admin");
    render(<App />);
    await screen.findByText(/Bienvenue, Sami Staff/);
    const staffCall = calls.find((c) => c.key === "GET /auth/me");
    const candCall = calls.find((c) => c.key === "GET /candidates/me");
    expect(staffCall.headers.Authorization).toBe("Bearer STAFF");
    expect(candCall.headers.Authorization).toBe("Bearer CAND");
  });

  it("affiche 403 pour un rôle sans droit sur les comptes staff", async () => {
    stored("ACADEMIC_IIT");
    go("/admin/comptes");
    render(<App />);
    expect(await screen.findByText(/403 — Accès refusé/)).toBeTruthy();
  });

  it("le menu reflète les droits : DIRECTION voit Formations mais pas Comptes", async () => {
    stored("DIRECTION");
    go("/admin");
    render(<App />);
    await screen.findByText(/Bienvenue, Sami Staff/);
    expect(screen.getByRole("link", { name: "Formations" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: /comptes staff/i })).toBeNull();
  });

  it("INTERVIEW_MANAGER n'a accès à aucun module catalogue", async () => {
    stored("INTERVIEW_MANAGER");
    go("/admin/formations");
    render(<App />);
    expect(await screen.findByText(/403 — Accès refusé/)).toBeTruthy();
  });
});
