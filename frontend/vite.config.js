import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const proxy = {
  '/api': { target: process.env.API_PROXY_TARGET || 'http://127.0.0.1:8000', ws: true },
}

export default defineConfig({
  plugins: [react(), tailwindcss()],
  optimizeDeps: { include: ['jsqr', 'recharts', '@firebase/app', '@firebase/auth'] },
  server: { proxy, strictPort: true, ...(process.env.FPS_E2E_DISABLE_HMR && { hmr: false }) },
  preview: { proxy },
})
