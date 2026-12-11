// API 客户端：自动适配「网关前缀」与「根前缀」两种同源访问。
const GATEWAY = '/app/fnmmeb'

export function apiBase() {
  const p = window.location.pathname || '/'
  return p.startsWith(GATEWAY) ? `${GATEWAY}/api/v1` : '/api/v1'
}

export async function apiPost(path, body) {
  const resp = await fetch(apiBase() + path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body || {}),
  })
  return resp.json()
}

export async function apiGet(path) {
  const resp = await fetch(apiBase() + path)
  return resp.json()
}

export function assetUrl(bookId, entryPath) {
  return `${apiBase()}/book/${bookId}/asset?path=${encodeURIComponent(entryPath)}`
}

export async function fetchEntryText(bookId, entryPath) {
  const json = await apiGet(`/book/${bookId}/file?path=${encodeURIComponent(entryPath)}`)
  if (!json.success) throw new Error(json.error?.message || '读取失败')
  return json.data.content
}
