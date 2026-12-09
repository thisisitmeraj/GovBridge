import { resolve } from "node:path";
import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, resolve(import.meta.dirname, ".."), "GOVBRIDGE_");
  const port = Number(env.GOVBRIDGE_API_PORT ?? 8000);
  if (!Number.isInteger(port) || port < 1 || port > 65535 || port === 5173) {
    throw new Error("GOVBRIDGE_API_PORT must be a valid port other than 5173");
  }
  const server = {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    cors: false,
    proxy: { "^/(health|api/journeys)$": `http://127.0.0.1:${port}` },
  };
  return { server, preview: server };
});
