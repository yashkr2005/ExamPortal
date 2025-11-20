import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/upload': 'http://localhost:8000',
      '/process': 'http://localhost:8000',
      '/questions': 'http://localhost:8000',
      '/static': 'http://localhost:8000',
      '/attempts': 'http://localhost:8000'
    }
  }
})
