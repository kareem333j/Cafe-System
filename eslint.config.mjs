import tseslint from "typescript-eslint";
import boundaries from "./tools/boundaries.mjs";
export default [
  { ignores: ["**/dist/**", "**/node_modules/**", "CafeSys-Handoff/**"] },
  ...tseslint.configs.recommended,
  {
    files: ["{frontend,backend,desktop,shared}/**/*.{ts,tsx}"],
    plugins: { cafe: { rules: { boundaries } } },
    rules: {
      "cafe/boundaries": "error",
      "@typescript-eslint/no-explicit-any": "error",
    },
  },
];
