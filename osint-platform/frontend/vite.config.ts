import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',   // Слушать все интерфейсы
    port: 5173,         // Стандартный порт Vite
    strictPort: false
  }
})
