/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// During development, run the backend (`adteam serve --port 8765`) and open
// http://localhost:5173/?token=<token printed by the backend>.
declare const process: { env: Record<string, string | undefined> };
const backend = process.env.ADTEAM_API ?? 'http://127.0.0.1:8765';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  base: '/',
  // Served locally from disk, so one bundle is fine.
  build: { outDir: 'dist', emptyOutDir: true, sourcemap: false, chunkSizeWarningLimit: 900 },
  server: {
    proxy: {
      '/api': {
        target: backend,
        changeOrigin: true,
        // The backend rejects foreign Origin headers; the dev server is a trusted proxy.
        configure: (proxy) => {
          const p = proxy as unknown as {
            on: (ev: 'proxyReq', fn: (req: { removeHeader: (h: string) => void }) => void) => void;
          };
          p.on('proxyReq', (req) => req.removeHeader('origin'));
        },
      },
    },
  },
  test: {
    environment: 'node',
    include: ['src/**/*.test.ts'],
  },
});
