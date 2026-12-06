import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  const target = env.SANAD_API_URL || env.VITE_API_PROXY_TARGET || 'http://localhost:8000';
  const apiKey = env.SANAD_API_KEY || '';

  // The key lives in the dev-server process, never in the client bundle.
  const proxy = {
    '/api': {
      target,
      changeOrigin: true,
      rewrite: (path: string) => path.replace(/^\/api/, ''),
      headers: apiKey ? { 'X-API-Key': apiKey } : undefined,
    },
  };

  return {
    plugins: [react()],
    server: {
      port: 5173,
      proxy,
    },
    preview: {
      port: 3000,
      proxy,
    },
  };
});
