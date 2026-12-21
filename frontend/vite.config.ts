import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: {
      "/cv": "http://127.0.0.1:8000",
      "/health": "http://127.0.0.1:8000",
      "/jobs": "http://127.0.0.1:8000",
      // Assez long pour la fenêtre de connexion (5 min) puis la lecture des annonces.
      "/offers": { target: "http://127.0.0.1:8000", timeout: 600000, proxyTimeout: 600000 },
      "/profile": "http://127.0.0.1:8000",
      "/auth": "http://127.0.0.1:8000",
      "/api/admin": "http://127.0.0.1:8000",
      "/rag": { target: "http://127.0.0.1:8000", timeout: 360000, proxyTimeout: 360000 },
    },
  },
});
