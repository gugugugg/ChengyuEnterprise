import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath } from 'node:url'

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    proxy: {
      '/api': { target: process.env.CY_STATION || 'http://127.0.0.1:7610' },
    },
  },
  build: {
    target: 'es2021',
    assetsDir: 'resources',
    sourcemap: false,
  },
})
