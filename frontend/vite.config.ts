import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// 127.0.0.1, not localhost: avoids IPv6 resolution surprises on Windows.
export const API_PROXY_TARGET = "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": { target: API_PROXY_TARGET },
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
  },
});
