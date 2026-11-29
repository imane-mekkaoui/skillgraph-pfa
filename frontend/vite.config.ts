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
      "/offers": { target: "http://127.0.0.1:8000", timeout: 180000, proxyTimeout: 180000 },
      "/profile": "http://127.0.0.1:8000",
      "/auth": "http://127.0.0.1:8000",
    },
  },
});
