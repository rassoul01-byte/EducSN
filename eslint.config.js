// ESLint (flat config) for the vanilla JS frontend: catches undefined variables,
// duplicate keys, unreachable code... before they reach users.
import js from "@eslint/js";
import globals from "globals";

export default [
  js.configs.recommended,
  {
    files: ["frontend/**/*.js"],
    languageOptions: {
      ecmaVersion: 2022,
      sourceType: "module",
      globals: {
        ...globals.browser,
        Chart: "readonly", // loaded from the CDN in index.html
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
    files: ["tools/**/*.js"],
    languageOptions: { ecmaVersion: 2022, sourceType: "module", globals: { ...globals.node } },
  },
];
