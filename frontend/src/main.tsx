import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";
import App from "./App";

// Easter egg for whoever opens DevTools: the owl sees all.
console.log(
  "%c🦉 CLAVICULE%c the owl sees every file:line. Read-only by design — go peek at the graph.",
  "color:#e9b45e;font-size:15px;font-weight:bold",
  "color:#b9ae9c;font-size:12px"
);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>
);
