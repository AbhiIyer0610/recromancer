import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { createApiClient } from "./api/client";

const container = document.getElementById("root");
if (container === null) {
  throw new Error("Root element missing");
}

createRoot(container).render(
  <StrictMode>
    <App api={createApiClient()} />
  </StrictMode>,
);
