import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  // Не "assets": этот путь занят маршрутом карточки /assets/:id, и nginx отдавал 404 при обновлении страницы.
  build: { assetsDir: "static" },
  server: {
    port: 5173,
    proxy: {
      "/api": "http://127.0.0.1:8000",
    },
  },
});
