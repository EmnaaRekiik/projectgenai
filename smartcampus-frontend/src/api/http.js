import { API_BASE_URL, API_PREFIX } from "../config";
import { ApiError, parseValidation } from "./errors";
import { session, persistent, KEYS } from "../lib/storage";

/**
 * Types d'authentification supportés par le backend :
 *  - "staff"     -> Authorization: Bearer <token staff>      (/auth/login)
 *  - "candidate" -> Authorization: Bearer <token candidat>   (/candidates/login)
 *  - "visitor"   -> X-Visitor-Token: <token de session>      (/visitor/sessions)
 * Un token candidat n'ouvre JAMAIS les routes staff (contrat v0.5.0).
 */

function authHeaders(auth, explicitVisitorToken) {
  if (auth === "staff") {
    const t = session.get(KEYS.staffAuth)?.access_token;
    return t ? { Authorization: `Bearer ${t}` } : {};
  }
  if (auth === "candidate") {
    const t = session.get(KEYS.candidateAuth)?.access_token;
    return t ? { Authorization: `Bearer ${t}` } : {};
  }
  if (auth === "visitor") {
    const t = explicitVisitorToken ?? persistent.get(KEYS.visitorSession)?.token;
    return t ? { "X-Visitor-Token": t } : {};
  }
  return {};
}

function buildUrl(path, query) {
  const url = `${API_BASE_URL}${API_PREFIX}${path}`;
  if (!query) return url;
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(query)) {
    if (v !== undefined && v !== null && v !== "") params.append(k, String(v));
  }
  const qs = params.toString();
  return qs ? `${url}?${qs}` : url;
}

// Événement global : AuthContext (Partie 2) l'écoute pour déconnecter proprement.
export const AUTH_EXPIRED_EVENT = "smartcampus:auth-expired";

/**
 * Options notables :
 *  - visitorToken : ajoute X-Visitor-Token EN PLUS de l'auth candidat (route /claim : deux preuves requises).
 *  - expire401=false : un 401 ne signifie PAS « session expirée » (ex. mauvais mot de passe actuel,
 *    jeton visiteur manquant) -> ne pas déconnecter l'utilisateur.
 */
export async function request(path, { method = "GET", query, body, auth, visitorToken, signal, expire401 = true } = {}) {
  const headers = { Accept: "application/json", ...authHeaders(auth, visitorToken) };
  if (auth !== "visitor" && visitorToken) headers["X-Visitor-Token"] = visitorToken;
  const form = body instanceof FormData; // le navigateur fixe la frontière multipart
  if (body !== undefined && !form) headers["Content-Type"] = "application/json";

  let response;
  try {
    response = await fetch(buildUrl(path, query), {
      method,
      headers,
      body: form ? body : body !== undefined ? JSON.stringify(body) : undefined,
      signal,
    });
  } catch (err) {
    if (err?.name === "AbortError") throw err; // annulation volontaire : on laisse passer
    throw new ApiError({ status: 0, detail: "Network error" });
  }

  if (response.status === 204) return null;

  let data = null;
  const text = await response.text();
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }

  if (!response.ok) {
    const detail = data?.detail ?? response.statusText;
    const retry = Number(response.headers.get("Retry-After"));
    const error = new ApiError({
      status: response.status,
      detail,
      retryAfter: Number.isFinite(retry) && retry > 0 ? retry : undefined,
      fieldErrors: response.status === 422 ? parseValidation(detail) : undefined,
    });
    // 401 sur une route authentifiée staff/candidat => jeton expiré/révoqué.
    if (response.status === 401 && expire401 && (auth === "staff" || auth === "candidate")) {
      window.dispatchEvent(new CustomEvent(AUTH_EXPIRED_EVENT, { detail: { auth } }));
    }
    throw error;
  }
  return data;
}

export const get = (path, opts) => request(path, { ...opts, method: "GET" });
export const post = (path, body, opts) => request(path, { ...opts, method: "POST", body });
export const patch = (path, body, opts) => request(path, { ...opts, method: "PATCH", body });
export const del = (path, opts) => request(path, { ...opts, method: "DELETE" });
