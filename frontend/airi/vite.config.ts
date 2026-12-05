import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ mode }) => {
  const target = loadEnv(mode, process.cwd(), 'AIRI_').AIRI_API_TARGET || 'http://127.0.0.1:8000'
  const proxy = { '/api': { target }, '/media': { target } }

  return { plugins: [react()], server: { proxy }, preview: { proxy } }
})
