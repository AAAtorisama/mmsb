<template>
  <div class="app">
    <header class="toolbar">
      <div class="brand">
        <span class="logo">编</span>
        <div class="brand-text">
          <div class="title">{{ book ? (book.metadata.title || book.fileName) : '咩咩书编' }}</div>
          <div class="subtitle" v-if="book">{{ (book.metadata.authors && book.metadata.authors.length) ? book.metadata.authors.join('、') : '未署名' }} · {{ book.version || 'EPUB' }}</div>
          <div class="subtitle" v-else>EPUB 精修工作台</div>
        </div>
      </div>
      <div class="spacer"></div>
      <template v-if="book">
        <button class="btn" @click="openMeta">元数据</button>
        <button class="btn" @click="showCover = true">封面</button>
        <button class="btn" @click="openToc">目录</button>
        <button class="btn" @click="showFind = true">查找替换</button>
        <button class="btn" @click="doValidate">自检</button>
        <span class="sep"></span>
        <button class="btn" @click="splitCurrent">拆分</button>
        <button class="btn" @click="mergeCurrent">合并下章</button>
        <button class="btn" @click="moveChapter(-1)">上移</button>
        <button class="btn" @click="moveChapter(1)">下移</button>
        <button class="btn" :disabled="!hasDirty" @click="saveCopy">另存副本</button>
        <button class="btn primary" :disabled="!hasDirty" @click="saveOverwrite">覆盖保存</button>
      </template>
    </header>

    <div class="body" v-if="book">
      <aside class="sidebar">
        <div class="section-title">章节（书脊）</div>
        <ul class="list spine">
          <li v-for="(s, i) in book.spine" :key="s.id" :class="{ active: activePath === s.path }" @click="openEntry(s.path)">
            <span class="idx">{{ i + 1 }}</span>{{ chapterTitle(s) }}
          </li>
        </ul>
        <div class="section-title">资源</div>
        <ul class="list res">
          <li v-for="r in book.resources" :key="r.id" :class="{ active: activePath === r.path }" @click="openEntry(r.path)">
            <span class="tag">{{ extOf(r.path) }}</span>{{ baseName(r.path) }}
          </li>
        </ul>
      </aside>

      <main class="center">
        <div class="tabs" v-if="openFiles.length">
          <div v-for="t in openFiles" :key="t.path" class="tab" :class="{ active: t.path === activePath }" @click="activate(t.path)">
            <span class="tab-name">{{ baseName(t.path) }}</span>
            <span v-if="t.dirty" class="dot">●</span>
            <span class="close" @click.stop="closeTab(t.path)">×</span>
          </div>
        </div>
        <div class="editor-host" ref="editorHost"></div>
        <div class="empty" v-if="!openFiles.length">从左侧选择一个章节开始编辑</div>
      </main>

      <section class="preview">
        <div class="section-title">实时预览</div>
        <iframe class="preview-frame" ref="previewFrame" sandbox="allow-same-origin"></iframe>
      </section>
    </div>

    <div class="welcome" v-if="!book && !loading">
      <h1>咩咩书编</h1>
      <p v-if="error" class="error">{{ error }}</p>
      <template v-else>
        <p>请从飞牛文件管理器双击 <b>.epub</b> 文件打开本应用。</p>
        <p class="muted">（在地址栏附加 <code>?path=文件路径</code> 也可直接打开）</p>
      </template>
    </div>
    <div class="loading" v-if="loading">正在打开…</div>

    <!-- 元数据 -->
    <div class="mask" v-if="showMeta" @click.self="showMeta = false">
      <div class="dialog">
        <h3>编辑元数据</h3>
        <label>标题<input v-model="metaForm.title" /></label>
        <label>作者（每行一个）<textarea v-model="metaForm.authors" rows="2"></textarea></label>
        <label>语言<input v-model="metaForm.language" placeholder="zh-CN" /></label>
        <label>简介<textarea v-model="metaForm.description" rows="3"></textarea></label>
        <div class="dialog-actions">
          <button class="btn" @click="showMeta = false">取消</button>
          <button class="btn primary" @click="applyMeta">应用到 OPF（标记未保存）</button>
        </div>
      </div>
    </div>

    <!-- 封面 -->
    <div class="mask" v-if="showCover" @click.self="showCover = false">
      <div class="dialog">
        <h3>替换封面</h3>
        <p class="muted">选择图片（png/jpg/gif/webp/svg），将写入包内并更新 OPF 封面引用。</p>
        <input type="file" accept="image/*" @change="onCoverFile" />
        <div class="dialog-actions">
          <button class="btn" @click="showCover = false">取消</button>
        </div>
      </div>
    </div>

    <!-- 查找替换 -->
    <div class="mask" v-if="showFind" @click.self="showFind = false">
      <div class="dialog wide">
        <h3>全书查找替换</h3>
        <div class="find-row">
          <input v-model="findForm.query" placeholder="查找内容" @keyup.enter="runSearch" />
          <input v-model="findForm.replacement" placeholder="替换为（可选）" />
        </div>
        <div class="find-row">
          <label class="inline"><input type="checkbox" v-model="findForm.regex" /> 正则</label>
          <label class="inline"><input type="checkbox" v-model="findForm.caseSensitive" /> 区分大小写</label>
          <select v-model="findForm.scope">
            <option value="spine">仅正文（书脊）</option>
            <option value="all">全部文本资源</option>
          </select>
          <button class="btn" @click="runSearch">查找</button>
          <button class="btn primary" :disabled="!findResults.total" @click="runReplace">全部替换</button>
        </div>
        <div class="find-results">
          <p v-if="findResults.total">共 {{ findResults.total }} 处，分布在 {{ findResults.files.length }} 个文件</p>
          <ul>
            <li v-for="f in findResults.files" :key="f.path">
              <b>{{ baseName(f.path) }}</b>（{{ f.count }}）
              <div v-for="(m, i) in f.matches.slice(0, 3)" :key="i" class="snippet">…{{ m.snippet }}…</div>
            </li>
          </ul>
        </div>
        <div class="dialog-actions"><button class="btn" @click="showFind = false">关闭</button></div>
      </div>
    </div>

    <!-- 目录 -->
    <div class="mask" v-if="showToc" @click.self="showToc = false">
      <div class="dialog wide">
        <h3>目录（TOC）</h3>
        <div class="toc-list">
          <div v-for="(n, i) in tocFlat" :key="i" :style="{ paddingLeft: (n.depth * 18) + 'px' }" class="toc-item">
            <a @click="openEntry(n.path)">{{ n.title || '(无标题)' }}</a>
            <span class="muted"> {{ n.path }}</span>
          </div>
        </div>
        <div class="dialog-actions">
          <button class="btn" @click="rebuildToc">按书脊重建目录</button>
          <button class="btn" @click="editNavFile">编辑目录文件</button>
          <button class="btn" @click="showToc = false">关闭</button>
        </div>
      </div>
    </div>

    <!-- 通用结果/提示 -->
    <div class="mask" v-if="dialog.show" @click.self="dialog.show = false">
      <div class="dialog">
        <h3>{{ dialog.title }}</h3>
        <div class="dialog-body">
          <p v-if="dialog.text" class="ok">{{ dialog.text }}</p>
          <ul v-if="dialog.errors.length" class="err-list"><li v-for="e in dialog.errors" :key="e">错误：{{ e }}</li></ul>
          <ul v-if="dialog.warnings.length" class="warn-list"><li v-for="w in dialog.warnings" :key="w">警告：{{ w }}</li></ul>
          <ul v-if="dialog.infos.length" class="info-list"><li v-for="i in dialog.infos" :key="i">{{ i }}</li></ul>
        </div>
        <button class="btn primary" @click="dialog.show = false">关闭</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, onBeforeUnmount, computed, nextTick } from 'vue'
import { apiPost, apiGet, fetchEntryText, assetUrl } from './api.js'
import { buildPreviewHtml } from './preview.js'
import { EditorView, basicSetup } from 'codemirror'
import { EditorState } from '@codemirror/state'
import { html as htmlLang } from '@codemirror/lang-html'
import { css as cssLang } from '@codemirror/lang-css'

const book = ref(null)
const openFiles = ref([])
const activePath = ref('')
const loading = ref(false)
const error = ref('')
const editorHost = ref(null)
const previewFrame = ref(null)
const pendingExtra = ref([])
const dialog = reactive({ show: false, title: '', text: '', errors: [], warnings: [], infos: [] })

const showMeta = ref(false)
const showCover = ref(false)
const showFind = ref(false)
const showToc = ref(false)
const metaForm = reactive({ title: '', authors: '', language: '', description: '' })
const findForm = reactive({ query: '', replacement: '', regex: false, caseSensitive: false, scope: 'spine' })
const findResults = reactive({ total: 0, files: [] })
const tocItems = ref([])

let view = null
let previewTimer = null
let lastPreviewPath = ''
const cssText = new Map()

const currentTab = computed(() => openFiles.value.find((t) => t.path === activePath.value) || null)
const hasDirty = computed(() => openFiles.value.some((t) => t.dirty) || pendingExtra.value.length > 0)
const tocFlat = computed(() => {
  const out = []
  const walk = (items, depth) => {
    for (const it of items || []) {
      out.push({ title: it.title, path: it.path, depth })
      if (it.children && it.children.length) walk(it.children, depth + 1)
    }
  }
  walk(tocItems.value, 0)
  return out
})

const baseName = (p) => (p || '').split('/').pop()
const extOf = (p) => (p.split('.').pop() || '').toLowerCase()
const chapterTitle = (s) => s.href.replace(/\.[^.]+$/, '').split('/').pop()
const isTextPath = (p) => /\.(xhtml|html|css|opf|ncx|xml|txt|svg)$/i.test(p)

async function openBook(path) {
  loading.value = true
  error.value = ''
  try {
    const json = await apiPost('/book/open', { path })
    if (!json.success) {
      error.value = json.error?.message || '打开失败'
      return
    }
    const data = json.data
    cssText.clear()
    const resourcePaths = new Set(data.resources.map((r) => r.path))
    for (const r of data.resources) {
      if (/\.css$/i.test(r.path)) {
        try { cssText.set(r.path, await fetchEntryText(data.bookId, r.path)) } catch (e) { /* ignore */ }
      }
    }
    data.resourcePaths = resourcePaths
    data.cssText = cssText
    book.value = data
    openFiles.value = []
    pendingExtra.value = []
    activePath.value = ''
    if (data.spine.length) await openEntry(data.spine[0].path)
  } catch (e) {
    error.value = String(e)
  } finally {
    loading.value = false
  }
}

function ensureTab(path, content) {
  let tab = openFiles.value.find((t) => t.path === path)
  if (tab) {
    if (content != null) { tab.content = content; tab.dirty = true }
  } else {
    tab = reactive({ path, content: content == null ? '' : content, dirty: content != null })
    openFiles.value.push(tab)
  }
  return tab
}

async function openEntry(path) {
  if (!isTextPath(path)) { window.open(assetUrl(book.value.bookId, path), '_blank'); return }
  if (!openFiles.value.find((t) => t.path === path)) {
    try {
      const content = await fetchEntryText(book.value.bookId, path)
      ensureTab(path, content)
      // ensureTab with content marks dirty; for plain open reset dirty
      const t = openFiles.value.find((x) => x.path === path)
      if (t) t.dirty = false
    } catch (e) { error.value = String(e); return }
  }
  await activate(path)
  if (showToc.value) showToc.value = false
}

async function activate(path) {
  activePath.value = path
  const tab = currentTab.value
  if (!tab) return
  await nextTick()
  loadEditor(tab)
  schedulePreview()
}

function loadEditor(tab) {
  if (!editorHost.value) return
  const lang = /\.css$/i.test(tab.path) ? cssLang() : htmlLang()
  const state = EditorState.create({
    doc: tab.content,
    extensions: [
      basicSetup,
      lang,
      EditorView.updateListener.of((u) => {
        if (u.docChanged) {
          tab.content = u.state.doc.toString()
          tab.dirty = true
          if (/\.css$/i.test(tab.path)) cssText.set(tab.path, tab.content)
          schedulePreview()
        }
      }),
    ],
  })
  if (!view) view = new EditorView({ state, parent: editorHost.value })
  else view.setState(state)
}

function closeTab(path) {
  const i = openFiles.value.findIndex((t) => t.path === path)
  if (i < 0) return
  openFiles.value.splice(i, 1)
  if (activePath.value === path) {
    if (openFiles.value.length) activate(openFiles.value[Math.max(0, i - 1)].path)
    else { activePath.value = ''; if (view) view.setState(EditorState.create({ doc: '' })); if (previewFrame.value) previewFrame.value.srcdoc = '' }
  }
}

function schedulePreview() {
  clearTimeout(previewTimer)
  previewTimer = setTimeout(renderPreview, 250)
}

function renderPreview() {
  if (!previewFrame.value) return
  const tab = currentTab.value
  let targetPath = ''
  if (tab && /\.(xhtml|html)$/i.test(tab.path)) targetPath = tab.path
  else if (lastPreviewPath) targetPath = lastPreviewPath
  if (!targetPath) { previewFrame.value.srcdoc = '<p style="font-family:serif;color:#999;padding:16px">选择正文章节后显示预览。</p>'; return }
  lastPreviewPath = targetPath
  const tabObj = openFiles.value.find((t) => t.path === targetPath)
  if (!tabObj) return
  previewFrame.value.srcdoc = buildPreviewHtml(book.value, targetPath, tabObj.content)
}

function changes() {
  const list = openFiles.value.filter((t) => t.dirty).map((t) => ({ path: t.path, content: t.content }))
  const extra = pendingExtra.value.map((c) => ({ path: c.path, contentBase64: c.contentBase64 }))
  return [...list, ...extra]
}

function afterSave() {
  openFiles.value.forEach((t) => (t.dirty = false))
  pendingExtra.value = []
}

async function saveCopy() {
  if (!book.value || !hasDirty.value) return
  let targetPath
  const custom = window.prompt('另存为（留空则自动生成“原名(编辑).epub”）：', '')
  if (custom === null) return
  if (custom && custom.trim()) targetPath = custom.trim()
  const json = await apiPost(`/book/${book.value.bookId}/save`, { mode: 'copy', changes: changes(), targetPath })
  if (json.success) { afterSave(); showDialog('已另存副本', json.data.savedPath, [], [], []) }
  else alert(json.error?.message || '保存失败')
}

async function saveOverwrite() {
  if (!book.value || !hasDirty.value) return
  if (!confirm('覆盖保存将修改原文件（会自动生成 .bak 备份）。确定继续？')) return
  const json = await apiPost(`/book/${book.value.bookId}/save`, { mode: 'overwrite', changes: changes() })
  if (json.success) { afterSave(); showDialog('已覆盖保存', `备份文件：${json.data.backupPath || '（无）'}`, [], [], []) }
  else alert(json.error?.message || '保存失败')
}

async function doValidate() {
  if (!book.value) return
  const json = await apiPost(`/book/${book.value.bookId}/validate`, {})
  if (json.success) showDialog('自检结果', '', json.data.errors, json.data.warnings, json.data.infos)
  else alert(json.error?.message || '自检失败')
}

function currentPath() {
  const t = currentTab.value
  if (t) return t.path
  const s = book.value.spine[0]
  return s ? s.path : ''
}

async function commitStructural(changes, note) {
  const json = await apiPost(`/book/${book.value.bookId}/save`, { mode: 'copy', changes })
  if (!json.success) { alert(json.error?.message || '结构保存失败'); return }
  await openBook(json.data.savedPath)
  alert(`${note}\n已另存为：${json.data.savedPath}`)
}

async function splitCurrent() {
  if (!book.value) return
  if (hasDirty.value) { alert('请先保存当前未保存的修改，再执行结构操作'); return }
  const path = currentPath()
  if (!path) return
  const hj = await apiGet(`/book/${book.value.bookId}/headings?path=${encodeURIComponent(path)}`)
  if (!hj.success) { alert(hj.error?.message || '读取标题失败'); return }
  const hs = hj.data.headings
  if (hs.length < 2) { alert('该章节只有一个或没有标题，无法按标题拆分'); return }
  const list = hs.map((h, i) => `${i}: ${'　'.repeat(h.level - 1)}${h.text}`).join('\n')
  const ans = window.prompt('选择拆分点（该标题及其后内容将成为新章节）：\n' + list, '1')
  if (ans === null) return
  const idx = parseInt(ans, 10)
  if (isNaN(idx)) { alert('无效选择'); return }
  const json = await apiPost(`/book/${book.value.bookId}/split`, { path, headingIndex: idx })
  if (!json.success) { alert(json.error?.message || '拆分失败'); return }
  await commitStructural(json.data.changes, `已拆分为：${json.data.newPath}`)
}

async function mergeCurrent() {
  if (!book.value) return
  if (hasDirty.value) { alert('请先保存当前未保存的修改，再执行结构操作'); return }
  const path = currentPath()
  if (!path) return
  if (!confirm('将当前章节与下一章合并（下一章文件会被删除）？')) return
  const json = await apiPost(`/book/${book.value.bookId}/merge`, { path })
  if (!json.success) { alert(json.error?.message || '合并失败'); return }
  await commitStructural(json.data.changes, `已合并（移除：${json.data.removedPath}）`)
}

async function moveChapter(dir) {
  if (!book.value) return
  if (hasDirty.value) { alert('请先保存当前未保存的修改，再执行结构操作'); return }
  const paths = book.value.spine.map((s) => s.path)
  const p = currentPath()
  let i = paths.indexOf(p)
  if (i < 0) i = 0
  const j = i + dir
  if (j < 0 || j >= paths.length) { alert('已到边界'); return }
  ;[paths[i], paths[j]] = [paths[j], paths[i]]
  const json = await apiPost(`/book/${book.value.bookId}/reorder`, { order: paths })
  if (!json.success) { alert(json.error?.message || '调整顺序失败'); return }
  await commitStructural(json.data.changes, '已调整章节顺序')
}

function openMeta() {
  const m = book.value.metadata || {}
  metaForm.title = m.title || ''
  metaForm.authors = (m.authors || []).join('\n')
  metaForm.language = ''
  metaForm.description = m.description || ''
  showMeta.value = true
}

async function applyMeta() {
  const authors = metaForm.authors.split(/[\n,，、;；]+/).map((s) => s.trim()).filter(Boolean)
  const json = await apiPost(`/book/${book.value.bookId}/metadata`, {
    title: metaForm.title || undefined,
    authors,
    language: metaForm.language || undefined,
    description: metaForm.description || undefined,
  })
  if (json.success) {
    ensureTab(json.data.path, json.data.content)
    showMeta.value = false
    await activate(json.data.path)
    alert('元数据已应用到 OPF（尚未保存），请点击“另存副本/覆盖保存”落盘。')
  } else alert(json.error?.message || '应用失败')
}

function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result).split(',')[1])
    reader.onerror = reject
    reader.readAsDataURL(file)
  })
}

async function onCoverFile(e) {
  const file = e.target.files && e.target.files[0]
  if (!file) return
  const b64 = await fileToBase64(file)
  const json = await apiPost(`/book/${book.value.bookId}/cover`, { filename: file.name, mediaType: file.type || undefined, dataBase64: b64 })
  if (!json.success) { alert(json.error?.message || '封面处理失败'); return }
  for (const c of json.data.changes) {
    if (c.content != null) ensureTab(c.path, c.content)
    else if (c.contentBase64 != null) {
      const idx = pendingExtra.value.findIndex((x) => x.path === c.path)
      const item = { path: c.path, contentBase64: c.contentBase64 }
      if (idx >= 0) pendingExtra.value[idx] = item
      else pendingExtra.value.push(item)
    }
  }
  showCover.value = false
  alert('封面已更新（尚未保存），请点击“另存副本/覆盖保存”落盘。')
}

async function runSearch() {
  const json = await apiPost(`/book/${book.value.bookId}/search`, {
    query: findForm.query, regex: findForm.regex, caseSensitive: findForm.caseSensitive, scope: findForm.scope,
  })
  if (json.success) { findResults.total = json.data.total; findResults.files = json.data.files }
  else alert(json.error?.message || '查找失败')
}

async function runReplace() {
  if (!findForm.query) return
  if (!confirm(`将替换所有匹配（共 ${findResults.total} 处，涉及多个文件），替换结果会标记为未保存。继续？`)) return
  const json = await apiPost(`/book/${book.value.bookId}/replace`, {
    query: findForm.query, replacement: findForm.replacement, regex: findForm.regex, caseSensitive: findForm.caseSensitive, scope: findForm.scope,
  })
  if (!json.success) { alert(json.error?.message || '替换失败'); return }
  let first = ''
  for (const c of json.data.changes) {
    ensureTab(c.path, c.content)
    if (!first) first = c.path
  }
  showFind.value = false
  if (first) await activate(first)
  alert(`已替换 ${json.data.total} 处（尚未保存）。`)
}

async function openToc() {
  const json = await apiGet(`/book/${book.value.bookId}/toc`)
  if (json.success) { tocItems.value = json.data.items; showToc.value = true }
  else alert(json.error?.message || '读取目录失败')
}

function editNavFile() {
  if (book.value.navigationPath) { showToc.value = false; openEntry(book.value.navigationPath) }
}

async function rebuildToc() {
  const json = await apiPost(`/book/${book.value.bookId}/toc/rebuild`, {})
  if (!json.success) { alert(json.error?.message || '重建目录失败'); return }
  ensureTab(json.data.path, json.data.content)
  showToc.value = false
  await activate(json.data.path)
  alert('目录已按当前书脊重建（尚未保存），请点击“另存副本/覆盖保存”落盘。')
}

function showDialog(title, text, errors, warnings, infos) {
  dialog.title = title; dialog.text = text || ''; dialog.errors = errors || []; dialog.warnings = warnings || []; dialog.infos = infos || []; dialog.show = true
}

function beforeUnload(e) {
  if (hasDirty.value) { e.preventDefault(); e.returnValue = '' }
}

onMounted(() => {
  const p = new URL(window.location.href).searchParams.get('path')
  if (p) openBook(p)
  window.addEventListener('beforeunload', beforeUnload)
})
onBeforeUnmount(() => window.removeEventListener('beforeunload', beforeUnload))
</script>
