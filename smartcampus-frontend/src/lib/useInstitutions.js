import { institutionsApi } from "../api";
import { useAsync } from "./useAsync";

// La liste IIT/ISB change très rarement : on la garde en mémoire pour toute la session de l'onglet.
let cache = null;

export function useInstitutions() {
  const state = useAsync(async (signal) => {
    if (cache) return cache;
    const data = await institutionsApi.list(signal);
    cache = data;
    return data;
  }, []);
  const byId = Object.fromEntries((state.data ?? []).map((i) => [i.id, i]));
  return { ...state, institutions: state.data ?? [], byId };
}
