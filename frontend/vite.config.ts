import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Em desenvolvimento, as chamadas /api vão para o backend da aplicação
// (backend/backend.py, porta 8080), que consulta as lojas REST.
const BACKEND = 'http://127.0.0.1:8080'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { '/api': BACKEND },
  },
  preview: {
    proxy: { '/api': BACKEND },
  },
})
