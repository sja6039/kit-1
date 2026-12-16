import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],

  // Keep Rust compile errors from `tauri dev` visible instead of clearing the screen.
  clearScreen: false,
  server: {
    // Tauri's dev window loads this exact port (devUrl in tauri.conf.json), so fail rather
    // than silently move to another one.
    port: 1420,
    strictPort: true,
    watch: {
      // Rust changes are rebuilt by Tauri, not Vite.
      ignored: ["**/src-tauri/**"],
    },
  },
});
