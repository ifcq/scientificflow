import { defineConfig } from "vite";

// Build local, same-origin static resources for the Python wheel.
// No Vite development server or CDN is required to run ScientificFlow.
export default defineConfig({
  build: {
    outDir: "../scientificflow/web_dist",
    emptyOutDir: true,
    target: "es2022",
    sourcemap: false,
  },
});
