import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // Otherwise it can listen on ::1 only, and tools that use 127.0.0.1 do not find it.
    host: '127.0.0.1',
    port: 5174,
    strictPort: true,
    // Same origin as in production, so the session cookie works the same way.
    proxy: { '/api': process.env.PAPERLINE_API ?? 'http://127.0.0.1:8000' },
  },
  // Everything stays a file of its own: the content policy does not allow data in the style sheet.
  build: {
    sourcemap: false,
    chunkSizeWarningLimit: 400,
    assetsInlineLimit: 0,
    // The first versions with light-dark(). For older ones it would be replaced by something that is
    // decided once for the whole page, and then the paper would have the colours of the desk.
    cssTarget: ['chrome123', 'edge123', 'firefox120', 'safari17.5'],
  },
  test: {
    environment: 'jsdom',
    include: ['tests/**/*.test.{ts,tsx}'],
    setupFiles: './tests/setup.ts',
    restoreMocks: true,
    testTimeout: 15_000,
  },
})
