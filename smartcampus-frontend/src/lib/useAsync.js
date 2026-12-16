import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Hook de chargement : exécute `fn(signal)` au montage et quand `deps` changent.
 * Gère loading / error / data, et annule la requête précédente (AbortController)
 * pour éviter les « réponses périmées » (ex. changement rapide de filtre).
 */
export function useAsync(fn, deps = []) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const fnRef = useRef(fn);
  fnRef.current = fn;

  const run = useCallback(() => {
    const controller = new AbortController();
    setState((s) => ({ ...s, loading: true, error: null }));
    fnRef
      .current(controller.signal)
      .then((data) => setState({ data, error: null, loading: false }))
      .catch((error) => {
        if (error?.name === "AbortError") return;
        setState({ data: null, error, loading: false });
      });
    return () => controller.abort();
  }, []);

  useEffect(() => run(), [run, ...deps]); // eslint-disable-line react-hooks/exhaustive-deps

  return { ...state, reload: run };
}
