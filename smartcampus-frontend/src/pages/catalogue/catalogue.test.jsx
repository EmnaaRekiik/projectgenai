import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../../App";
import { mockApi } from "../../test/mockApi";

const IIT = { id: "i1", code: "IIT", name: "International Institute of Technology", created_at: "2026-01-01T00:00:00Z" };
const ISB = { id: "i2", code: "ISB", name: "International School of Business", created_at: "2026-01-01T00:00:00Z" };
const prog = (over = {}) => ({
  id: "p1", institution_id: "i1", code: "INFO-L", title: "Licence en Informatique", level: "LICENCE",
  duration_years: 3, description: "Formation en <b>informatique</b>.\nDeuxième ligne.",
  official_source_url: "https://iit.example/info", verified_at: "2026-11-20T10:00:00+01:00",
  status: "PUBLISHED", created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z", ...over,
});
const page = (items, total = items.length) => ({ items, total, limit: 12, offset: 0 });
const go = (path) => window.history.pushState({}, "", path);

beforeEach(() => { sessionStorage.clear(); localStorage.clear(); });

describe("Catalogue : liste", () => {
  it("affiche les formations avec l'établissement", async () => {
    mockApi({
      "GET /institutions": () => ({ body: [IIT, ISB] }),
      "GET /programs": () => ({ body: page([prog(), prog({ id: "p2", title: "Master Marketing", institution_id: "i2", code: "MKT-M", level: "OTHER" })]) }),
    });
    go("/formations");
    render(<App />);
    expect(await screen.findByRole("link", { name: "Licence en Informatique" })).toBeTruthy();
    expect(screen.getByText("2 formations")).toBeTruthy();
    expect(await screen.findAllByText("ISB")).toBeTruthy();
    const card = screen.getByRole("link", { name: "Licence en Informatique" }).closest("article");
    expect(within(card).getByText("IIT")).toBeTruthy();
    expect(within(card).getByText("Licence")).toBeTruthy();
    expect(within(card).getByText("3 ans")).toBeTruthy();
  });

  it("n'envoie pas q pour 1 seul caractère (le backend répondrait 422), mais l'envoie dès 2", async () => {
    const calls = mockApi({
      "GET /institutions": () => ({ body: [IIT] }),
      "GET /programs": () => ({ body: page([prog()]) }),
    });
    go("/formations");
    render(<App />);
    await screen.findByRole("link", { name: "Licence en Informatique" });
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Rechercher"), "i");
    expect(await screen.findByText(/au moins 2 caractères/)).toBeTruthy();
    await act(async () => { await new Promise((r) => setTimeout(r, 550)); });
    expect(calls.filter((c) => c.key === "GET /programs").every((c) => !c.params.has("q"))).toBe(true);

    await user.type(screen.getByLabelText("Rechercher"), "nfo");
    await waitFor(() => expect(calls.some((c) => c.key === "GET /programs" && c.params.get("q") === "info")).toBe(true), { timeout: 2000 });
    expect(window.location.search).toContain("q=info");
  });

  it("filtre par niveau et synchronise l'URL", async () => {
    const calls = mockApi({
      "GET /institutions": () => ({ body: [IIT] }),
      "GET /programs": () => ({ body: page([prog()]) }),
    });
    go("/formations");
    render(<App />);
    await screen.findByRole("link", { name: "Licence en Informatique" });
    const user = userEvent.setup();
    await user.selectOptions(screen.getByLabelText("Niveau"), "ENGINEERING");
    await waitFor(() => expect(calls.some((c) => c.params.get("level") === "ENGINEERING")).toBe(true));
    expect(window.location.search).toContain("level=ENGINEERING");
  });

  it("calcule offset/limit pour la pagination", async () => {
    const calls = mockApi({
      "GET /institutions": () => ({ body: [IIT] }),
      "GET /programs": () => ({ body: page([prog()], 30) }),
    });
    go("/formations");
    render(<App />);
    await screen.findByText("Page 1 sur 3");
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: /suivant/i }));
    await screen.findByText("Page 2 sur 3");
    const last = calls.filter((c) => c.key === "GET /programs").at(-1);
    expect(last.params.get("offset")).toBe("12");
    expect(last.params.get("limit")).toBe("12");
  });

  it("explique honnêtement un catalogue vide", async () => {
    mockApi({
      "GET /institutions": () => ({ body: [IIT] }),
      "GET /programs": () => ({ body: page([]) }),
    });
    go("/formations");
    render(<App />);
    expect(await screen.findByText(/Aucune formation n'est encore publiée/)).toBeTruthy();
  });

  it("affiche une erreur avec bouton Réessayer si l'API est indisponible", async () => {
    mockApi({
      "GET /institutions": () => ({ body: [IIT] }),
      "GET /programs": () => ({ status: 503, body: { detail: "db" } }),
    });
    go("/formations");
    render(<App />);
    expect(await screen.findByRole("button", { name: /réessayer/i })).toBeTruthy();
  });
});

describe("Catalogue : détail", () => {
  const specs = [{ id: "s1", program_id: "p1", code: "IA", title: "Intelligence artificielle", description: "Spécialité IA", official_source_url: "https://iit.example/ia", verified_at: "2026-11-20T10:00:00Z", created_at: "x" }];
  const courses = [
    { id: "c1", program_id: "p1", specialization_id: null, code: "MATH1", title: "Mathématiques", semester: 1, credits: 6, description: null, official_source_url: "https://iit.example", verified_at: "2026-11-20T10:00:00Z", created_at: "x" },
    { id: "c2", program_id: "p1", specialization_id: "s1", code: "ML1", title: "Machine learning", semester: 2, credits: 4, description: null, official_source_url: "https://iit.example", verified_at: "2026-11-20T10:00:00Z", created_at: "x" },
    { id: "c3", program_id: "p1", specialization_id: null, code: "ALGO1", title: "Algorithmique", semester: 1, credits: 4, description: null, official_source_url: "https://iit.example", verified_at: "2026-11-20T10:00:00Z", created_at: "x" },
  ];
  const rules = [
    { id: "r1", program_id: "p1", kind: "DOCUMENT", title: "Relevé de notes", description: "Dernier relevé", publication_status: "PUBLISHED", valid_from: null, valid_to: null, official_source_url: "http://insecure.example/x", verified_at: "2026-11-20T10:00:00Z", created_at: "x" },
    { id: "r2", program_id: "p1", kind: "ADMISSION", title: "Baccalauréat", description: "Bac requis", publication_status: "PUBLISHED", valid_from: "2026-09-01T00:00:00Z", valid_to: "2027-08-31T00:00:00Z", official_source_url: "https://iit.example/adm", verified_at: "2026-11-20T10:00:00Z", created_at: "x" },
  ];
  const tuition = [{ id: "t1", program_id: "p1", label: "Frais annuels", amount: "4500.00", currency: "TND", academic_year: "2026-2027", note: null, publication_status: "PUBLISHED", valid_from: null, valid_to: null, official_source_url: "https://iit.example/fees", verified_at: "2026-11-20T10:00:00Z", created_at: "x" }];
  const terms = [{ id: "pt1", program_id: "p1", label: "Trois tranches", academic_year: "2026-2027", payment_mode: "INSTALLMENTS", installments_count: 3, first_payment_percent: "40.00", schedule_description: "40 % à l'inscription", note: null, publication_status: "PUBLISHED", valid_from: null, valid_to: null, official_source_url: "https://iit.example/pay", verified_at: "2026-11-20T10:00:00Z", created_at: "x" }];

  const routes = () => ({
    "GET /institutions": () => ({ body: [IIT] }),
    "GET /programs/p1": () => ({ body: prog() }),
    "GET /programs/p1/specializations": () => ({ body: specs }),
    "GET /programs/p1/courses": () => ({ body: courses }),
    "GET /programs/p1/admission-rules": () => ({ body: rules }),
    "GET /programs/p1/tuition": () => ({ body: tuition }),
    "GET /programs/p1/payment-terms": () => ({ body: terms }),
  });

  it("affiche la présentation en texte brut (pas de HTML interprété) et les spécialités", async () => {
    mockApi(routes());
    go("/formations/p1");
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Licence en Informatique" })).toBeTruthy();
    // Le « <b> » du backend est affiché tel quel : aucun élément <b> créé.
    expect(screen.getByText(/<b>informatique<\/b>/)).toBeTruthy();
    expect(document.querySelector("main b")).toBeNull();
    expect(await screen.findByText("Intelligence artificielle")).toBeTruthy();
  });

  it("regroupe les matières par semestre avec total de crédits et filtre par spécialité", async () => {
    mockApi(routes());
    go("/formations/p1?onglet=programme");
    render(<App />);
    expect(await screen.findByRole("heading", { name: /Semestre 1/ })).toBeTruthy();
    expect(screen.getByText(/— 10 crédits/)).toBeTruthy(); // 6 + 4
    const user = userEvent.setup();
    await user.selectOptions(screen.getByLabelText("Spécialité"), "common");
    expect(screen.queryByText("Machine learning")).toBeNull();
    expect(screen.getByText("Mathématiques")).toBeTruthy();
  });

  it("groupe l'admission par type et n'affiche jamais un lien http non sécurisé", async () => {
    mockApi(routes());
    go("/formations/p1?onglet=admission");
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Conditions d'admission" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Documents requis" })).toBeTruthy();
    const links = screen.getAllByRole("link", { name: /Source officielle/ });
    expect(links.every((a) => a.href.startsWith("https://"))).toBe(true);
    expect(screen.getByText(/Valable du/)).toBeTruthy();
  });

  it("formate les frais (chaîne Decimal) et les modalités de paiement", async () => {
    mockApi(routes());
    go("/formations/p1?onglet=frais");
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Année universitaire 2026-2027" })).toBeTruthy();
    expect(screen.getByText(/4\s?500/)).toBeTruthy();
    expect(screen.getByText("Paiement en 3 échéances")).toBeTruthy();
    expect(screen.getByText("40 %")).toBeTruthy();
  });

  it("navigue entre onglets au clavier (flèche droite)", async () => {
    mockApi(routes());
    go("/formations/p1");
    render(<App />);
    await screen.findByRole("heading", { name: "Licence en Informatique" });
    const user = userEvent.setup();
    screen.getByRole("tab", { name: /Présentation/ }).focus();
    await user.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: /Programme/ }).getAttribute("aria-selected")).toBe("true");
    expect(window.location.search).toContain("onglet=programme");
  });

  it("n'invente aucun tarif quand rien n'est vérifié", async () => {
    mockApi({ ...routes(), "GET /programs/p1/tuition": () => ({ body: [] }), "GET /programs/p1/payment-terms": () => ({ body: [] }) });
    go("/formations/p1?onglet=frais");
    render(<App />);
    expect(await screen.findByText(/Aucun montant n'est affiché/)).toBeTruthy();
  });

  it("affiche « introuvable » pour une formation non publiée (404)", async () => {
    mockApi({ "GET /institutions": () => ({ body: [IIT] }) });
    go("/formations/inconnu");
    render(<App />);
    expect(await screen.findByText("Formation introuvable")).toBeTruthy();
  });
});
