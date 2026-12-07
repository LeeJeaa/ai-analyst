import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const apiProxyTarget = env.API_PROXY_TARGET || env.VITE_API_BASE_URL || "http://localhost:8000";
  const devApiKey = env.DEV_API_KEY || env.API_KEY;

  return {
    plugins: [react()],
    build: {
      // CI runs from a clean checkout. Local Windows environments can deny rmSync
      // on generated asset directories, so avoid deleting dist there.
      emptyOutDir: process.env.CI === "true",
    },
    resolve: {
      alias: {
        "@": path.resolve(__dirname, "./src"),
      },
    },
    server: {
      proxy: {
        "/api": {
          target: apiProxyTarget,
          changeOrigin: true,
          configure(proxy) {
            proxy.on("proxyReq", (proxyReq) => {
              if (devApiKey) {
                proxyReq.setHeader("X-API-Key", devApiKey);
              }
            });
          },
        },
      },
    },
  };
});
