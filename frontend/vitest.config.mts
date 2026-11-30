import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  // Lets tests import "@/lib/api" the same way the app does (see tsconfig.json "paths").
  resolve: { tsconfigPaths: true },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.{ts,tsx}"],
    // UI tests with user-event can exceed the 5 s default on slow or busy machines.
    testTimeout: 15_000,
  },
});
