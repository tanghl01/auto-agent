import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const host = '127.0.0.1';
const target = 'http://127.0.0.1:8000';
const proxy = {
  '/api': { target },
  '/ws': { target, ws: true },
};

export default defineConfig({
  plugins: [react()],
  server: { host, port: 8081, proxy },
  preview: { host, port: 8081, proxy },
});
