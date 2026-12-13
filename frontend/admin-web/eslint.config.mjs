import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const ALLOWED_COMMENT = /^\s*(eslint-|@ts-|global\s|\/\s*<reference)/;

const noCommentsPlugin = {
  rules: {
    "no-comments": {
      meta: { type: "suggestion", schema: [] },
      create(context) {
        return {
          Program() {
            for (const comment of context.sourceCode.getAllComments()) {
              if (!ALLOWED_COMMENT.test(comment.value)) {
                context.report({
                  loc: comment.loc,
                  message: "No comments in code (CLAUDE.md); say it with names and types.",
                });
              }
            }
          },
        };
      },
    },
  },
};

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  globalIgnores([
    ".next/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
  ]),
  {
    plugins: { local: noCommentsPlugin },
    rules: {
      "local/no-comments": "error",
      "max-lines": ["error", { max: 300, skipBlankLines: true, skipComments: true }],
      "max-lines-per-function": ["error", { max: 40, skipBlankLines: true, skipComments: true }],
      "max-params": ["error", 5],
      "max-depth": ["error", 3],
      complexity: ["error", 10],
      "no-console": ["error", { allow: ["warn", "error"] }],
      eqeqeq: "error",
    },
  },
]);

export default eslintConfig;
