import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

// The built interface is committed inside the Python package, so running the program needs no Node.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: { outDir: '../src/flat_finder/web', emptyOutDir: true },
  server: { proxy: { '/api': { target: 'http://127.0.0.1:8765', headers: { origin: 'http://127.0.0.1:8765' } } } },
});
