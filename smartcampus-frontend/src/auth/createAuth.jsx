import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { session } from "../lib/storage";
import { AUTH_EXPIRED_EVENT } from "../api";

/**
 * Fabrique un couple { Provider, useAuth } pour une identité (staff OU candidat).
 * Les deux identités sont totalement indépendantes (jetons, stockage, expiration),
 * comme dans le backend : un token candidat n'a jamais de droits staff.
 *
 * État exposé :
 *  - user / isAuthenticated
 *  - ready            : false tant que le jeton stocké n'a pas été revalidé (évite un flash
 *                       « non connecté » au rechargement de la page)
 *  - endedReason      : pourquoi la session s'est terminée ("expired" | "password-changed" | "deleted" | null).
 *                       Porté par le contexte (et non par le state du routeur) : la redirection vers la page de
 *                       connexion est faite par les gardes de route, dont l'ordre d'exécution n'est pas garanti.
 *  - sessionExpired   : raccourci pour endedReason === "expired"
 *  - login(credentials), logout(), forget(reason), setUser(user)
 */
export function createAuth({ kind, storageKey, loginApi, meApi, logoutApi }) {
  const Ctx = createContext(null);

  function readStored() {
    const stored = session.get(storageKey);
    if (!stored?.access_token) return null;
    if (stored.expires_at && new Date(stored.expires_at).getTime() <= Date.now()) {
      session.remove(storageKey);
      return null;
    }
    return stored;
  }

  function Provider({ children }) {
    const [auth, setAuth] = useState(readStored);
    const [ready, setReady] = useState(() => !session.get(storageKey)?.access_token);
    const [endedReason, setEndedReason] = useState(null);

    const clear = useCallback((reason = null) => {
      session.remove(storageKey);
      setAuth(null);
      setEndedReason(reason);
    }, []);

    // 1) Au chargement : revalider le jeton stocké auprès du serveur (rafraîchit aussi le profil).
    useEffect(() => {
      let cancelled = false;
      const stored = readStored();
      if (!stored) {
        setAuth(null);
        setReady(true);
        return;
      }
      meApi()
        .then((user) => {
          if (cancelled) return;
          const next = { ...stored, user };
          session.set(storageKey, next);
          setAuth(next);
        })
        .catch(() => {
          // 401 : l'événement AUTH_EXPIRED nettoie déjà. Autre erreur (réseau) : on garde la session.
        })
        .finally(() => !cancelled && setReady(true));
      return () => {
        cancelled = true;
      };
    }, []);

    // 2) Le client HTTP signale un 401 sur une route authentifiée -> session terminée.
    useEffect(() => {
      const onExpired = (event) => {
        if (event.detail?.auth === kind) clear("expired");
      };
      window.addEventListener(AUTH_EXPIRED_EVENT, onExpired);
      return () => window.removeEventListener(AUTH_EXPIRED_EVENT, onExpired);
    }, [clear]);

    // 3) Déconnexion automatique à l'heure d'expiration du jeton (TTL serveur : 1 à 72 h).
    useEffect(() => {
      if (!auth?.expires_at) return undefined;
      const delay = new Date(auth.expires_at).getTime() - Date.now();
      if (delay <= 0) {
        clear("expired");
        return undefined;
      }
      const timer = setTimeout(() => clear("expired"), Math.min(delay, 2 ** 31 - 1));
      return () => clearTimeout(timer);
    }, [auth?.expires_at, clear]);

    const login = useCallback(async (credentials) => {
      const data = await loginApi(credentials); // { access_token, expires_at, user }
      const stored = { access_token: data.access_token, expires_at: data.expires_at, user: data.user };
      session.set(storageKey, stored);
      setAuth(stored);
      setEndedReason(null);
      return data.user;
    }, []);

    const logout = useCallback(async () => {
      try {
        await logoutApi(); // révoque le jeton côté serveur (le jeton est encore stocké ici)
      } catch {
        /* même si la révocation échoue, on se déconnecte localement */
      }
      clear(null);
    }, [clear]);

    // Fin de session LOCALE sans appel serveur (jetons déjà révoqués : changement de mot de passe, compte supprimé).
    const forget = useCallback((reason = null) => clear(reason), [clear]);

    const setUser = useCallback((user) => {
      setAuth((current) => {
        if (!current) return current;
        const next = { ...current, user };
        session.set(storageKey, next);
        return next;
      });
    }, []);

    const value = useMemo(
      () => ({
        user: auth?.user ?? null,
        isAuthenticated: !!auth,
        expiresAt: auth?.expires_at ?? null,
        ready,
        endedReason,
        sessionExpired: endedReason === "expired",
        login,
        logout,
        forget,
        setUser,
      }),
      [auth, ready, endedReason, login, logout, forget, setUser]
    );

    return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
  }

  function useAuth() {
    const ctx = useContext(Ctx);
    if (!ctx) throw new Error(`useAuth(${kind}) doit être utilisé dans son Provider`);
    return ctx;
  }

  return { Provider, useAuth };
}
