import "@fontsource/creepster/latin-400.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { createApiClient } from "./api/client";
import "./theme/tokens.css";
import "./theme/halloween.css";
import "./theme/styles.css";

const container = document.getElementById("root");
if (container === null) {
  throw new Error("Root element missing");
}

createRoot(container).render(
  <StrictMode>
    <App api={createApiClient()} />
  </StrictMode>,
);
