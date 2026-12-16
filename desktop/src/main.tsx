import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import "./styles.css";
import { theme, themeToCssVariables } from "./theme/theme";

// Theme values become CSS variables on the root, so styles.css never repeats a color.
for (const [name, value] of Object.entries(themeToCssVariables(theme))) {
  document.documentElement.style.setProperty(name, value);
}

const root = document.getElementById("root");
if (!root) {
  throw new Error("index.html is missing the #root element.");
}

ReactDOM.createRoot(root).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
