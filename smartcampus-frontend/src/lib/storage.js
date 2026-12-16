// Accès sécurisé au stockage navigateur (peut lever une exception : mode privé, quota...).
// - sessionStorage : jetons staff et candidat (effacés à la fermeture de l'onglet)
// - localStorage   : session visiteur (permet de reprendre la conversation, TTL 24 h côté serveur)

const PREFIX = "smartcampus.";

function safe(store) {
  return {
    get(key) {
      try {
        const raw = store.getItem(PREFIX + key);
        return raw ? JSON.parse(raw) : null;
      } catch {
        return null;
      }
    },
    set(key, value) {
      try {
        store.setItem(PREFIX + key, JSON.stringify(value));
      } catch {
        /* stockage indisponible : l'app continue en mémoire */
      }
    },
    remove(key) {
      try {
        store.removeItem(PREFIX + key);
      } catch {
        /* ignoré */
      }
    },
  };
}

export const session = safe(window.sessionStorage);
export const persistent = safe(window.localStorage);

export const KEYS = {
  staffAuth: "staff.auth",          // { access_token, expires_at, user }
  candidateAuth: "candidate.auth",  // { access_token, expires_at, user }
  visitorSession: "visitor.session" // { id, token, expires_at }
};
