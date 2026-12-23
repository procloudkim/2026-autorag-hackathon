import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import type { Plugin } from "vite";
import { defineConfig } from "vitest/config";

// 개발 서버 전용 설정입니다. 번들에는 들어가지 않아요.
const apiTarget = "http://127.0.0.1:8600";

const FAVICON_PATH = "favicon.svg";
const FAVICON_SVG =
  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">' +
  '<rect width="32" height="32" rx="6" fill="#1f4e79"/>' +
  '<path d="M9 22 16 10l7 12" fill="none" stroke="#fff" stroke-width="2" stroke-linejoin="round"/>' +
  '<circle cx="9" cy="22" r="2.5" fill="#fff"/><circle cx="16" cy="10" r="2.5" fill="#fff"/>' +
  '<circle cx="23" cy="22" r="2.5" fill="#fff"/></svg>\n';

// 아이콘을 원본 트리에 두지 않고 빌드 결과와 개발 서버에서만 만들어 제공합니다.
function favicon(): Plugin {
  return {
    name: "riskgraph-favicon",
    generateBundle() {
      this.emitFile({ type: "asset", fileName: FAVICON_PATH, source: FAVICON_SVG });
    },
    configureServer(server) {
      server.middlewares.use(`/${FAVICON_PATH}`, (_request, response) => {
        response.setHeader("Content-Type", "image/svg+xml");
        response.end(FAVICON_SVG);
      });
    },
  };
}

export default defineConfig({
  plugins: [react(), tailwindcss(), favicon()],
  server: {
    proxy: {
      "/api": apiTarget,
      "/ready": apiTarget,
      "/analyze": apiTarget,
    },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
    sourcemap: false,
    cssCodeSplit: false,
    assetsInlineLimit: 0,
    modulePreload: { polyfill: false },
    chunkSizeWarningLimit: 1500,
    rolldownOptions: {
      output: {
        // 배포 경로가 고정되도록 내용 해시를 이름에 넣지 않습니다.
        entryFileNames: "assets/app.js",
        chunkFileNames: "assets/[name].js",
        assetFileNames: (asset) => (asset.names.some((name) => name.endsWith(".css")) ? "assets/app.css" : "assets/[name][extname]"),
      },
    },
  },
  test: {
    environment: "node",
    include: ["src/**/*.test.{ts,tsx}"],
  },
});
