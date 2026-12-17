import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
      proxy: {
          '/sort-media': 'http://localhost:5000',
          '/find-media': 'http://localhost:5000',
          '/job-status': 'http://localhost:5000',
          '/gallery': 'http://localhost:5000',
          '/outputs': 'http://localhost:5000',
          '/pick-path': 'http://localhost:5000',
      }
  }
})
