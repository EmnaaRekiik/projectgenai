// Formatage d'affichage (français / Tunisie). Aucune donnée n'est modifiée, seulement présentée.

const dateFmt = new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "long", year: "numeric" });

export function formatDate(iso) {
  if (!iso) return null;
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? null : dateFmt.format(d);
}

// Les Decimal Pydantic v2 sont sérialisés en CHAÎNES JSON ("1500.00") : on convertit ici.
export function formatMoney(amount, currency = "TND") {
  const n = Number(amount);
  if (!Number.isFinite(n)) return String(amount ?? "");
  try {
    return new Intl.NumberFormat("fr-FR", {
      style: "currency",
      currency,
      minimumFractionDigits: Number.isInteger(n) ? 0 : 2,
      maximumFractionDigits: 2,
    }).format(n);
  } catch {
    return `${n} ${currency}`; // code devise inconnu du navigateur
  }
}

export function formatPercent(value) {
  const n = Number(value);
  return Number.isFinite(n) ? `${Number.isInteger(n) ? n : n.toFixed(2)} %` : "";
}

// Période de validité : une borne vide = illimitée (contrat T7).
export function formatValidity(from, to) {
  const a = formatDate(from);
  const b = formatDate(to);
  if (a && b) return `Valable du ${a} au ${b}`;
  if (a) return `Valable à partir du ${a}`;
  if (b) return `Valable jusqu'au ${b}`;
  return null;
}

export function truncate(text, max = 180) {
  if (!text) return "";
  return text.length > max ? `${text.slice(0, max).trimEnd()}…` : text;
}

// N'autorise que https pour les liens de sources (défense en profondeur ; le backend l'impose déjà).
export function safeHttpsUrl(url) {
  try {
    const u = new URL(url);
    return u.protocol === "https:" ? u : null;
  } catch {
    return null;
  }
}

export function formatDateTime(iso) {
  if (!iso) return null;
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? null : d.toLocaleString("fr-FR", { dateStyle: "long", timeStyle: "short" });
}

export function formatTime(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
}
