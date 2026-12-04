import js from "@eslint/js";
import { defineConfig, globalIgnores } from "eslint/config";
import jsxA11y from "eslint-plugin-jsx-a11y";
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import tseslint from "typescript-eslint";

// Import edges from design.md ("Layout and import edges"). Relative imports are the only
// project imports, so these rules are written against relative paths.
const RELATIVE_IMPORT = { regex: "^\\.{1,2}/" };

export default defineConfig([
  globalIgnores(["dist", "coverage", "node_modules"]),
  {
    files: ["**/*.{ts,tsx}"],
    extends: [
      js.configs.recommended,
      tseslint.configs.recommended,
      reactHooks.configs.flat.recommended,
      jsxA11y.flatConfigs.recommended,
    ],
    languageOptions: {
      ecmaVersion: 2022,
      globals: globals.browser,
    },
  },
  {
    files: ["eslint.config.js"],
    extends: [js.configs.recommended],
    languageOptions: { globals: globals.node },
  },
  // components may not import the API client or validators as values.
  {
    files: ["src/components/**/*.{ts,tsx}"],
    ignores: ["**/*.test.{ts,tsx}"],
    rules: {
      "no-restricted-imports": "off",
      "@typescript-eslint/no-restricted-imports": [
        "error",
        {
          patterns: [
            {
              group: ["**/api/client", "**/api/client.ts", "**/api/validate", "**/api/validate.ts"],
              message: "Components receive the API client as props (design.md, import edges).",
              allowTypeImports: true,
            },
          ],
        },
      ],
    },
  },
  // api/* never imports UI, text or theme modules.
  {
    files: ["src/api/**/*.{ts,tsx}"],
    ignores: ["**/*.test.{ts,tsx}"],
    rules: {
      "no-restricted-imports": [
        "error",
        {
          patterns: [
            {
              group: [
                "**/components/**",
                "**/text/**",
                "**/theme/**",
                "**/App",
                "**/App.tsx",
                "**/copy",
                "**/examples",
              ],
              message: "api/* may import only other api/* modules (design.md, import edges).",
            },
          ],
        },
      ],
    },
  },
  // audio/* and motion.ts never import UI, API or App modules.
  {
    files: ["src/audio/**/*.ts", "src/motion.ts"],
    ignores: ["**/*.test.{ts,tsx}"],
    rules: {
      "no-restricted-imports": [
        "error",
        {
          patterns: [
            {
              group: ["**/components/**", "**/api/**", "**/App", "**/App.tsx", "**/copy", "**/art/**"],
              message: "audio/* and motion.ts may import only each other (design.md, import edges).",
            },
          ],
        },
      ],
    },
  },
  // text/*, theme/contrast.ts, copy.ts and examples.ts import nothing from src.
  {
    files: ["src/text/**/*.ts", "src/theme/contrast.ts", "src/copy.ts", "src/examples.ts"],
    ignores: ["**/*.test.{ts,tsx}"],
    rules: {
      "no-restricted-imports": [
        "error",
        {
          patterns: [
            {
              regex: RELATIVE_IMPORT.regex,
              message: "This module must not import other project modules (design.md, import edges).",
            },
          ],
        },
      ],
    },
  },
]);
