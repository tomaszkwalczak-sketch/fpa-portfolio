import { defineConfig } from 'vitest/config'

// The landing page owns the site root; Forecast Studio is assembled next to it at /forecast/ by the deploy workflow.
// Everything it needs (fonts, scroll library, scripts, styles) is bundled into dist/assets: the Content-Security-Policy is 'self' only.
export default defineConfig({
  base: '/',
  build: {
    outDir: 'dist',
    sourcemap: false,
    assetsInlineLimit: 0,
    // ONE stylesheet for both pages, in import order. With the default (split per page) the styles the two pages share, phone.css among them,
    // end up in a shared file that loads BEFORE each page's own, and then the laptop rules would win over the phone rules.
    cssCodeSplit: false,
    // two pages: the landing page and /powerbi/ (the Management report)
    rollupOptions: { input: { main: 'index.html', powerbi: 'powerbi/index.html' } },
  },
  // vmThreads: the default worker pools fail to start under the Node version of this PC; this pool works everywhere.
  test: { css: { include: [/\.css/] }, environment: 'node', include: ['src/**/*.test.ts'], pool: 'vmThreads' },
})
