// 预览构造：把当前章 XHTML 中的 CSS 内联、图片/资源 URL 重写为 asset 接口。
import { assetUrl } from './api.js'

function dirOf(path) {
  const i = path.lastIndexOf('/')
  return i >= 0 ? path.slice(0, i) : ''
}

// 以 basePath 所在目录为基准解析相对 href（posix 语义）。
export function resolvePath(basePath, href) {
  if (!href) return ''
  if (/^[a-z]+:\/\//i.test(href) || href.startsWith('data:')) return href
  const stack = (href.startsWith('/') ? '' : dirOf(basePath)).split('/').filter(Boolean)
  for (const part of href.split('/')) {
    if (part === '' || part === '.') continue
    if (part === '..') stack.pop()
    else stack.push(part)
  }
  return stack.join('/')
}

// book: { bookId, resourcePaths:Set, cssText:Map(path->text) }
export function buildPreviewHtml(book, currentPath, html) {
  let out = html

  // 内联样式表
  out = out.replace(/<link\b[^>]*>/gi, (tag) => {
    if (!/rel\s*=\s*["']?stylesheet/i.test(tag)) return tag
    const m = /href\s*=\s*["']([^"']+)["']/i.exec(tag)
    if (!m) return tag
    const p = resolvePath(currentPath, m[1])
    const css = book.cssText.get(p)
    return css != null ? `<style>\n${css}\n</style>` : tag
  })

  // 重写 src/href 到 asset 接口（仅限包内存在的资源）
  out = out.replace(/\b(src|href)\s*=\s*["']([^"'#]+)["']/gi, (whole, attr, url) => {
    if (/^[a-z]+:\/\//i.test(url) || url.startsWith('data:') || url.startsWith('#')) return whole
    const p = resolvePath(currentPath, url)
    if (book.resourcePaths.has(p)) {
      return `${attr}="${assetUrl(book.bookId, p)}"`
    }
    return whole
  })

  return out
}
