import { tanstackRouter } from '@tanstack/router-plugin/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [
    // The router plugin has to come before the React one.
    tanstackRouter({ target: 'react', autoCodeSplitting: true }),
    react(),
  ],
  server: {
    // Vercel forwards /api the same way once the site is online.
    proxy: { '/api': process.env.API_URL ?? 'http://localhost:8000' },
  },
})
