import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

const LOCAL_HOSTS = new Set(["localhost", "127.0.0.1", "::1"]);

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "VITE_");
  const configuredApiBase = (env.VITE_API_BASE_URL ?? "").trim();
  let apiCspOrigin = "";

  if (configuredApiBase) {
    let apiUrl: URL;
    try {
      apiUrl = new URL(configuredApiBase);
    } catch {
      throw new Error("VITE_API_BASE_URL must be an HTTPS API origin.");
    }
    const localDevelopment =
      apiUrl.protocol === "http:" && LOCAL_HOSTS.has(apiUrl.hostname);
    if (apiUrl.protocol !== "https:" && !localDevelopment) {
      throw new Error("VITE_API_BASE_URL must use HTTPS (HTTP is permitted only for localhost development).");
    }
    if (apiUrl.username || apiUrl.password || apiUrl.pathname !== "/" || apiUrl.search || apiUrl.hash) {
      throw new Error("VITE_API_BASE_URL must be an origin only, without credentials, path, query or fragment.");
    }
    apiCspOrigin = apiUrl.origin;
  }

  return {
    // Relative asset paths allow the same build to run on the web and in the
    // AndroidX WebViewAssetLoader packaged origin.
    base: "./",
    plugins: [
      react(),
      {
        name: "maalenex-api-csp-origin",
        transformIndexHtml(html: string) {
          return html.replaceAll("__MAALENEX_API_CSP_ORIGIN__", apiCspOrigin);
        },
      },
    ],
    server: {
      proxy: {
        "/api": {
          target: "http://127.0.0.1:8000",
          changeOrigin: false,
        },
        "/martin": {
          target: "http://127.0.0.1:3000",
          changeOrigin: false,
        },
      },
    },
  };
});
