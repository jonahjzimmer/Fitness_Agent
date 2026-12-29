import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    // Docker on Windows doesn't forward file-change events into the container, so poll instead.
    watch: { usePolling: true, interval: 300 },
    proxy: {
      '/chat': 'http://backend:8000',
      '/auth': 'http://backend:8000',
      '/me': 'http://backend:8000',
      '/health': 'http://backend:8000',
      '/strava': 'http://backend:8000',
    },
  },
})
