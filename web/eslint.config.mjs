import { dirname } from "path";
import { fileURLToPath } from "url";
import { FlatCompat } from "@eslint/eslintrc";

const __filename = fileURLToPath(import.meta.url);
const __dirname = dirname(__filename);

const compat = new FlatCompat({
  baseDirectory: __dirname,
});

const eslintConfig = [
  ...compat.extends("next/core-web-vitals", "next/typescript"),
  {
    ignores: [
      "node_modules/**",
      ".next/**",
      "out/**",
      "build/**",
      "next-env.d.ts",
      // Vendored pdfjs-dist worker (copied from node_modules for local
      // serving, never a CDN). Minified third-party code; linting it
      // is meaningless and fails CI on thousands of minified lines.
      "public/pdf.worker.min.mjs",
    ],
  },
];

export default eslintConfig;
