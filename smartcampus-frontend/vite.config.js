import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

// Le backend FastAPI n'active PAS CORS (voir app/main.py).
// En développement, Vite relaie donc /api vers le backend : pour le navigateur,
// front et API ont la même origine -> aucune erreur CORS.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const target = env.VITE_DEV_API_TARGET || "http://127.0.0.1:8001";
  return {
    plugins: [react()],
    server: {
      port: 5173,
      proxy: {
        "/api": { target, changeOrigin: true },
      },
    },
  };
});
