import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Vite dev server proxies API and sample data to the FastAPI backend.
// Production build output (frontend/dist) is served by FastAPI itself.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/sample-data': { target: 'http://127.0.0.1:8000', changeOrigin: true },
    },
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
  },
});
