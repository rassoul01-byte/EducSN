// ESLint (flat config) for the vanilla JS frontend: catches undefined variables,
// duplicate keys, unreachable code... before they reach users.
import js from "@eslint/js";
import globals from "globals";

export default [
  // Third-party files copied as published (frontend/vendor/README.md): not ours to lint
  { ignores: ["frontend/vendor/**"] },
  js.configs.recommended,
  {
    files: ["frontend/**/*.js"],
    languageOptions: {
      ecmaVersion: 2022,
      sourceType: "module",
      globals: {
        ...globals.browser,
        Chart: "readonly", // frontend/vendor/chartjs, loaded by index.html
      },
    },
    rules: {
      "no-unused-vars": ["warn", { args: "none", caughtErrors: "none" }],
      // Integrated windows and toasts only: confirmDialog() and notifyError() in ui_states.js
      "no-alert": "error",
    },
  },
  {
    // Repository scripts (Node)
    files: ["tools/**/*.js", "playwright.config.js"],
    languageOptions: { ecmaVersion: 2022, sourceType: "module", globals: { ...globals.node } },
  },
  {
    // End-to-end tests: Node, plus callbacks that run in the page
    files: ["e2e/**/*.js"],
    languageOptions: { ecmaVersion: 2022, sourceType: "module", globals: { ...globals.node, ...globals.browser } },
  },
];
