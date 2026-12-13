// Faux backend pour les tests.
// routes : { "METHOD /chemin": ({ headers, params, body }) => résultat }
// résultat : { status?, body?, headers? } ou { networkError: true } (fetch rejette, comme un réseau coupé)
export function mockApi(routes) {
  const calls = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url, init = {}) => {
      const [rawPath, qs = ""] = String(url).replace("/api/v1", "").split("?");
      const key = `${init.method || "GET"} ${rawPath}`;
      const params = new URLSearchParams(qs);
      const body = init.body ? JSON.parse(init.body) : undefined;
      calls.push({ key, headers: init.headers, body, params });

      const handler = routes[key];
      const result = handler
        ? handler({ headers: init.headers, params, body })
        : { status: 404, body: { detail: "nf" } };
      if (result.networkError) throw new TypeError("Failed to fetch");

      const { status = 200, body: payload = null, headers = {} } = result;
      return {
        ok: status >= 200 && status < 300,
        status,
        statusText: "",
        headers: { get: (name) => headers[name] ?? null },
        text: async () => (payload === null ? "" : JSON.stringify(payload)),
      };
    })
  );
  return calls;
}
