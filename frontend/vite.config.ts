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
    // The App tests render a lot of SVG in jsdom. A busy machine can take several times longer.
    testTimeout: 20_000,
    // By default Vitest replaces every CSS file, including `?raw` imports, with an empty string.
    // The theme tests read tokens.css and styles.css as text, so let those two through.
    css: { include: [/\/src\/theme\/[a-z]+\.css/] },
  },
});
