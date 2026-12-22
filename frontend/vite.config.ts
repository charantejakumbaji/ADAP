import { fileURLToPath } from "node:url"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vitest/config"

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  server: { port: 5173, strictPort: true },
  test: {
    environment: "jsdom",
    // Limit concurrent browser simulations on student laptops.
    maxWorkers: 1,
    setupFiles: "./tests/setup.ts",
    restoreMocks: true,
    unstubGlobals: true,
  },
})
