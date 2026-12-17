import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// The app is served from https://<static web app>/forecast/ (the landing page owns /), so every asset path starts with /forecast/.
export default defineConfig({
  base: '/forecast/',
  plugins: [react()],
  // the chart library is one lazy chunk (about 520 kB, 177 kB compressed), loaded only when Home opens
  build: { outDir: 'dist', sourcemap: false, chunkSizeWarningLimit: 600 },
  // vmThreads: the default worker pools fail to start under the Node version of this PC ("reading 'config'"); this pool works everywhere.
  test: { css: { include: [/(styles|mobile)\.css/] }, environment: 'node', include: ['src/**/*.test.ts'], pool: 'vmThreads' },
})
