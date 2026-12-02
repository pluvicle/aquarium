<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'

interface SpeciesFields {
  name: string
  english_name: string
  scientific_name: string
  location: string
  tank_type: string
  rarity: number
  description: string
  version: number
}

interface Species extends SpeciesFields {
  id: string
  images: string[]
}

interface CatalogResponse {
  items: Species[]
  locations: string[]
  can_edit: boolean
}

const query = ref('')
const location = ref('')
const appliedQuery = ref('')
const appliedLocation = ref('')
const records = ref<Species[]>([])
const locations = ref<string[]>([])
const canEdit = ref(false)
const loading = ref(false)
const saving = ref(false)
const conflict = ref(false)
const loadError = ref('')
const editError = ref('')
const notice = ref('')
const selected = ref<Species | null>(null)
const draft = ref<SpeciesFields | null>(null)
const editorTitle = ref<HTMLElement | null>(null)
const hasFilters = computed(() => Boolean(appliedQuery.value || appliedLocation.value))

async function loadCatalog(applyFilters = false) {
  loading.value = true
  loadError.value = ''
  if (applyFilters) {
    appliedQuery.value = query.value.trim()
    appliedLocation.value = location.value
  }
  const params = new URLSearchParams({ q: appliedQuery.value, location: appliedLocation.value })
  try {
    const response = await fetch(`/api/species?${params}`)
    if (!response.ok) throw new Error()
    const data: CatalogResponse = await response.json()
    records.value = data.items
    locations.value = data.locations
    canEdit.value = data.can_edit
  } catch {
    loadError.value = '物种数据加载失败，请重试。'
  } finally {
    loading.value = false
  }
}

async function openRecord(record: Species) {
  const { id, images, ...fields } = record
  selected.value = { id, images, ...fields }
  draft.value = { ...fields }
  editError.value = ''
  notice.value = ''
  conflict.value = false
  await nextTick()
  editorTitle.value?.focus()
}

function closeRecord() {
  selected.value = null
  draft.value = null
}

async function clearFilters() {
  query.value = ''
  location.value = ''
  await loadCatalog(true)
}

async function save() {
  if (!selected.value || !draft.value || saving.value || conflict.value) return
  saving.value = true
  editError.value = ''
  notice.value = ''
  try {
    const response = await fetch(`/api/species/${encodeURIComponent(selected.value.id)}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(draft.value),
    })
    if (!response.ok) {
      const data = await response.json()
      conflict.value = response.status === 409
      if (response.status === 401 || response.status === 403) {
        editError.value = '登录已失效或账号没有编辑权限，请重新登录管理账号。'
      } else {
        editError.value = typeof data.detail === 'string' ? data.detail : '请检查名称、展区、稀有度和简介。'
      }
      return
    }
    const updated: Species = await response.json()
    await openRecord(updated)
    notice.value = `已保存「${updated.name}」。`
    await loadCatalog()
  } catch {
    editError.value = '保存未能确认，请重试或重新加载列表检查。'
  } finally {
    saving.value = false
  }
}

onMounted(() => loadCatalog())
</script>

<template>
  <main>
    <section class="visit-banner">
      <div class="container">
        <a class="visit-back" href="/ocean/species.html">查看海洋图谱</a>
        <h1>物种管理</h1>
        <p>查找和维护馆内物种条目。</p>
      </div>
    </section>
    <div class="catalog container">
      <section class="panel">
        <div class="panel-heading">
          <h2>物种列表</h2>
          <a v-if="!canEdit && !loading" class="text-link" href="/login.html?next=species">管理账号登录</a>
        </div>
        <form class="filters" @submit.prevent="loadCatalog(true)">
          <label>
            搜索物种
            <input v-model="query" maxlength="120" placeholder="中文名、英文名或学名">
          </label>
          <label>
            展区
            <select v-model="location">
              <option value="">全部展区</option>
              <option v-for="area in locations" :key="area" :value="area">{{ area }}</option>
            </select>
          </label>
          <button class="visit-action" :disabled="loading || saving">查询</button>
          <button v-if="hasFilters" class="text-link reset" type="button" :disabled="loading || saving" @click="clearFilters">清除筛选</button>
        </form>
        <p v-if="loading" class="status" role="status">正在加载物种…</p>
        <p v-else-if="loadError" class="error" role="alert">{{ loadError }}</p>
        <p v-else class="status" role="status">{{ records.length ? `共 ${records.length} 种` : '没有符合条件的物种。' }}</p>
        <ul class="records">
          <li v-for="record in records" :key="record.id">
            <img :src="record.images[0]" alt="" loading="lazy" width="64" height="52">
            <div class="specimen">
              <strong>{{ record.name }}</strong>
              <span>{{ record.scientific_name || record.english_name }}</span>
            </div>
            <span class="area">{{ record.location }}</span>
            <button class="text-link" type="button" :disabled="saving" @click="openRecord(record)">
              {{ canEdit ? '编辑' : '查看' }}<span class="sr-only">{{ record.name }}</span>
            </button>
          </li>
        </ul>
      </section>

      <section v-if="selected && draft" class="panel detail" aria-labelledby="species-detail-title">
        <div class="panel-heading">
          <h2 id="species-detail-title" ref="editorTitle" tabindex="-1">{{ canEdit ? '编辑' : '物种详情' }} · {{ selected.name }}</h2>
          <button class="text-link" type="button" :disabled="saving" @click="closeRecord">关闭</button>
        </div>
        <p v-if="notice" class="status" role="status">{{ notice }}</p>
        <form v-if="canEdit" @submit.prevent="save">
          <fieldset :disabled="saving || loading">
            <div class="fields">
              <label>中文名<input v-model.trim="draft.name" maxlength="120" required></label>
              <label>英文名<input v-model.trim="draft.english_name" maxlength="120"></label>
              <label>学名<input v-model.trim="draft.scientific_name" maxlength="120"></label>
              <label>展区<input v-model.trim="draft.location" maxlength="120" required list="known-locations"></label>
              <datalist id="known-locations"><option v-for="area in locations" :key="area" :value="area"></option></datalist>
              <label>水槽或展示类型<input v-model.trim="draft.tank_type" maxlength="120"></label>
              <label>稀有度（1–5）
                <select v-model.number="draft.rarity"><option v-for="level in 5" :key="level" :value="level">{{ level }}</option></select>
              </label>
              <label class="description">简介<textarea v-model.trim="draft.description" maxlength="3000" rows="5" required></textarea></label>
            </div>
          </fieldset>
          <p v-if="editError" class="error" role="alert">{{ editError }}</p>
          <div class="actions">
            <button class="visit-action" :disabled="saving || loading || conflict">{{ saving ? '正在保存…' : '保存修改' }}</button>
            <button v-if="conflict" class="text-link" type="button" @click="closeRecord(); loadCatalog()">关闭并刷新列表</button>
          </div>
        </form>
        <template v-else>
          <p class="status">{{ selected.english_name }} · {{ selected.scientific_name }}</p>
          <p class="status">{{ selected.location }} · 稀有度 {{ selected.rarity }}/5</p>
          <p>{{ selected.description }}</p>
        </template>
      </section>
    </div>
  </main>
</template>

<style scoped>
.catalog { display: grid; align-items: start; gap: 1.25rem; padding-block: clamp(1.25rem, 4vw, 3rem); }
.catalog:has(.detail) { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); }
.panel { min-width: 0; padding: clamp(1rem, 3vw, 1.5rem); border: 1px solid #e0eaf1; border-radius: 1rem; background: white; }
.panel-heading { display: flex; justify-content: space-between; align-items: baseline; gap: .75rem; margin-bottom: 1rem; }
h2 { color: #153a59; font-size: 1.25rem; }
.filters, .actions { display: flex; align-items: end; flex-wrap: wrap; gap: .75rem; }
.filters label:first-child { flex: 1 1 12rem; }
.filters label:nth-child(2) { flex: 1 1 8rem; }
label { display: block; color: #1a3449; font-weight: 600; }
input, select, textarea { display: block; width: 100%; min-height: 2.75rem; margin-top: .25rem; padding: .5rem; border: 1px solid #a1b4c5; border-radius: .5rem; background: #fff; color: inherit; font: inherit; font-weight: 400; }
textarea { resize: vertical; }
button { min-height: 2.75rem; cursor: pointer; font: inherit; }
button:disabled { opacity: .55; cursor: default; }
.visit-action { font-weight: 600; }
.text-link { border: 0; background: transparent; color: #18548f; text-underline-offset: .2em; text-decoration: underline; }
.status, .error { margin-block: .75rem; font-size: .95rem; }
.status, .area { color: #47647d; }
.error { color: #962c2c; }
.records { list-style: none; }
.records li { display: grid; grid-template-columns: auto minmax(0, 1fr) auto auto; gap: .65rem; align-items: center; padding-block: .65rem; border-top: 1px solid #e0eaf1; }
.records img { display: block; object-fit: cover; border-radius: .5rem; background: #eaf3f9; }
.specimen span { display: block; overflow-wrap: anywhere; color: #47647d; font-size: .85rem; font-style: italic; }
.area { font-size: .85rem; }
.fields { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: .85rem; }
.description { grid-column: 1 / -1; }
fieldset { min-width: 0; border: 0; }
.actions { margin-top: 1rem; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
@media (max-width: 850px) { .catalog:has(.detail) { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 460px) {
  .records li { grid-template-columns: auto minmax(0, 1fr) auto; }
  .area { grid-column: 2; grid-row: 2; }
  .records button { grid-column: 3; grid-row: 1 / 3; }
}
</style>
