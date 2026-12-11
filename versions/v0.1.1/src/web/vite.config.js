import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 生产走飞牛统一网关子路径 /app/fnmmeb：用绝对基路径，避免相对 './assets' 在无尾斜杠时 404 白屏。
// 本地开发(dev)仍用相对路径。
export default defineConfig(({ command }) => ({
  base: command === 'build' ? '/app/fnmmeb/' : './',
  plugins: [vue()],
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    // CodeMirror 体量较大，拆为独立 chunk，改善首屏与缓存。
    rollupOptions: {
      output: {
        manualChunks: {
          codemirror: [
            'codemirror',
            '@codemirror/state',
            '@codemirror/view',
            '@codemirror/lang-html',
            '@codemirror/lang-css',
          ],
        },
      },
    },
  },
}))
