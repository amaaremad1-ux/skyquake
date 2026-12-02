import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The frontend talks to FastAPI through a same-origin /api proxy in development.
// For a deployed build, either serve the compiled SPA from FastAPI or set
// VITE_API_BASE to the public API origin.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  preview: {
    port: 4173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
})
