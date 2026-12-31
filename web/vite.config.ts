import { createHash } from 'node:crypto'

import { tanstackRouter } from '@tanstack/router-plugin/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, type Plugin } from 'vite'

import vercel from './vercel.json' with { type: 'json' }

/** What a page of the live site may load, run and connect to. Its only home is vercel.json. */
const policy = vercel.routes
  .flatMap(({ transforms = [] }) => transforms)
  .find(({ target }) => target.key === 'content-security-policy')!.args

/** The live site only runs a script inside index.html when the policy has its hash. */
const checkScripts: Plugin = {
  name: 'check-scripts',
  apply: 'build',
  transformIndexHtml: {
    order: 'post',
    handler(html) {
      for (const [, script = ''] of html.matchAll(/<script(?![^>]*\ssrc=)[^>]*>(.*?)<\/script>/gs)) {
        const hash = `'sha256-${createHash('sha256').update(script).digest('base64')}'`
        if (!policy.includes(hash)) {
          throw new Error(`A script in index.html changed. Put its new hash in script-src in vercel.json: ${hash}`)
        }
      }
    },
  },
}

export default defineConfig({
  plugins: [
    // The router plugin has to come before the React one.
    tanstackRouter({ target: 'react', autoCodeSplitting: true }),
    react(),
    checkScripts,
  ],
  server: {
    // Vercel forwards /api the same way once the site is online.
    proxy: { '/api': process.env.API_URL ?? 'http://localhost:8000' },
  },
  // The policy allows no file that is written into another one, which Vite does with small ones.
  build: { assetsInlineLimit: 0 },
  preview: {
    headers: { 'Content-Security-Policy': policy.replaceAll('${PHOTO_ORIGIN}', process.env.PHOTO_ORIGIN ?? '') },
  },
})
