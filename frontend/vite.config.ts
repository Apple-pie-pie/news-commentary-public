import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: Number(process.env.VITE_PORT || 5173),
    host: process.env.VITE_HOST || "0.0.0.0",
  },
  preview: {
    port: Number(process.env.VITE_PREVIEW_PORT || process.env.VITE_PORT || 4173),
    host: process.env.VITE_HOST || "0.0.0.0",
  },
});