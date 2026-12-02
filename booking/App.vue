<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

interface Slot {
  id: number
  starts_at: string
  remaining: number
}

interface Reservation {
  code: string
  starts_at: string
  quantity: number
}

class RequestError extends Error {
  constructor(message: string, readonly status: number) {
    super(message)
  }
}

const slots = ref<Slot[]>([])
const selectedDate = ref('')
const selectedSlot = ref<number | null>(null)
const quantity = ref(1)
const reviewing = ref(false)
const accountPage = location.pathname === '/my-reservations/'
const draftKey = 'aquarium-reservation-draft'
const reservations = ref<Reservation[]>([])
const accountName = ref('')
const accountLoading = ref(accountPage)
const accountError = ref('')
const signingOut = ref(false)
const justBooked = new URLSearchParams(location.search).has('booked')
const loading = ref(false)
const submitting = ref(false)
const slotsError = ref('')
const submissionError = ref('')
let pendingRequest: { slot_id: number; quantity: number; request_id: string } | undefined

const venueDate = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai',
  month: 'long',
  day: 'numeric',
  weekday: 'short',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
})
const formatSlot = (date: string) => venueDate.format(new Date(date))
const dayLabel = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai', month: 'long', day: 'numeric', weekday: 'short',
})
const timeLabel = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
})
// The API returns starts_at in the venue's UTC+08:00 timezone.
const dateKey = (slot: Slot) => slot.starts_at.slice(0, 10)
const dates = computed(() => {
  const byDay = new Map<string, { label: string; available: boolean }>()
  for (const slot of slots.value) {
    const key = dateKey(slot)
    const previous = byDay.get(key)
    byDay.set(key, {
      label: previous?.label ?? dayLabel.format(new Date(slot.starts_at)),
      available: Boolean(previous?.available || slot.remaining),
    })
  }
  return byDay
})
const dailySlots = computed(() => slots.value.filter(slot => dateKey(slot) === selectedDate.value))
const chosenSlot = computed(() => dailySlots.value.find(slot => slot.id === selectedSlot.value))
const maximum = computed(() => Math.min(10, chosenSlot.value?.remaining ?? 0))

function chooseDate() {
  selectedSlot.value = null
  quantity.value = 1
  submissionError.value = ''
}

function chooseSlot() {
  quantity.value = 1
  submissionError.value = ''
}

function review() {
  if (!chosenSlot.value || !Number.isInteger(quantity.value) || quantity.value < 1 || quantity.value > maximum.value) return
  submissionError.value = ''
  reviewing.value = true
}

async function request<T>(url: string, fallback: string, options?: RequestInit): Promise<T> {
  const response = await fetch(url, options).catch(() => {
    throw new Error('暂时无法连接预约服务，请稍后重试')
  })
  const data = await response.json().catch(() => null)
  if (!response.ok || data === null) {
    throw new RequestError(typeof data?.detail === 'string' ? data.detail : fallback, response.status)
  }
  return data
}

async function loadSlots() {
  loading.value = true
  slotsError.value = ''
  try {
    slots.value = await request<Slot[]>('/api/slots', '场次加载失败')
  } catch (error) {
    slotsError.value = (error as Error).message
  } finally {
    loading.value = false
  }
}

async function reserve() {
  if (submitting.value || selectedSlot.value === null) return
  submitting.value = true
  submissionError.value = ''
  try {
    if (pendingRequest?.slot_id !== selectedSlot.value || pendingRequest.quantity !== quantity.value) {
      pendingRequest = {
        slot_id: selectedSlot.value,
        quantity: quantity.value,
        request_id: crypto.randomUUID(),
      }
    }
    await request<Reservation>('/api/reservations', '预约提交失败', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(pendingRequest),
    })
    sessionStorage.removeItem(draftKey)
    location.replace('/my-reservations/?booked=1')
    return
  } catch (error) {
    if (error instanceof RequestError && error.status === 401) {
      sessionStorage.setItem(draftKey, JSON.stringify(pendingRequest))
      location.assign('/login.html?next=booking')
      return
    }
    submissionError.value = (error as Error).message
    if (error instanceof RequestError && [404, 409].includes(error.status)) {
      reviewing.value = false
      selectedSlot.value = null
      quantity.value = 1
      pendingRequest = undefined
      await loadSlots()
    }
  } finally {
    submitting.value = false
  }
}

async function loadAccount() {
  accountLoading.value = true
  accountError.value = ''
  try {
    const account = await request<{ username: string }>('/api/account/me', '账户加载失败')
    reservations.value = await request<Reservation[]>('/api/reservations', '预约记录加载失败')
    accountName.value = account.username
  } catch (error) {
    if (error instanceof RequestError && error.status === 401) {
      location.replace('/login.html?next=reservations')
      return
    }
    accountError.value = (error as Error).message
  } finally {
    accountLoading.value = false
  }
}

async function signOut() {
  signingOut.value = true
  accountError.value = ''
  try {
    const response = await fetch('/api/account/logout', { method: 'POST' })
    if (!response.ok) throw new Error()
    sessionStorage.removeItem(draftKey)
    location.replace('/booking/')
  } catch {
    accountError.value = '退出登录失败，请重试'
  } finally {
    signingOut.value = false
  }
}

async function loadBooking() {
  await loadSlots()
  if (slotsError.value) return
  const saved = sessionStorage.getItem(draftKey)
  if (!saved) return
  sessionStorage.removeItem(draftKey)
  try {
    const draft = JSON.parse(saved)
    const slot = slots.value.find(item => item.id === draft.slot_id)
    if (!slot || !Number.isInteger(draft.quantity) || draft.quantity < 1 || draft.quantity > 10) {
      submissionError.value = '原场次已失效，请重新选择'
      return
    }
    selectedDate.value = dateKey(slot)
    selectedSlot.value = slot.id
    quantity.value = draft.quantity
    pendingRequest = draft
    reviewing.value = true
  } catch {
    submissionError.value = '未能恢复预约信息，请重新选择'
  }
}

onMounted(accountPage ? loadAccount : loadBooking)
</script>

<template>
  <main>
    <section class="visit-banner">
      <div class="container">
        <a class="visit-back" href="/visit/guide.html">返回参观指南</a>
        <h1>{{ accountPage ? '我的预约' : '参观预约' }}</h1>
        <p v-if="!accountPage">选择参观场次和人数。预约仅保留参观名额，无需付款。</p>
      </div>
    </section>
    <div v-if="!accountPage" class="booking-layout container">
      <section class="booking-panel">
        <h2>{{ reviewing ? '核对预约信息' : '填写预约信息' }}</h2>
        <p v-if="loading" role="status">正在加载场次…</p>
        <div v-if="slotsError">
          <p class="error" role="alert">{{ slotsError }}</p>
          <button class="visit-action" type="button" :disabled="loading" @click="loadSlots">重新加载</button>
        </div>
        <p v-else-if="!loading && !slots.length">暂无可预约场次。</p>
        <form v-if="!reviewing && slots.length" @submit.prevent="review">
          <fieldset class="form-step" :disabled="submitting || loading || !!slotsError">
            <legend>参观日期</legend>
            <div class="choices">
              <label v-for="[date, day] in dates" :key="date" class="choice">
                <input v-model="selectedDate" type="radio" name="date" :value="date" :disabled="!day.available" @change="chooseDate">
                <span>{{ day.label }}<small v-if="!day.available">已约满</small></span>
              </label>
            </div>
          </fieldset>
          <fieldset v-if="selectedDate" class="form-step" :disabled="submitting || loading || !!slotsError">
            <legend>入馆场次（北京时间）</legend>
            <div class="choices">
              <label v-for="slot in dailySlots" :key="slot.id" class="choice">
                <input v-model="selectedSlot" type="radio" name="slot" :value="slot.id" :disabled="!slot.remaining" @change="chooseSlot">
                <span>{{ timeLabel.format(new Date(slot.starts_at)) }}<small>{{ slot.remaining ? `余 ${slot.remaining} 人` : '已约满' }}</small></span>
              </label>
            </div>
          </fieldset>
          <div v-if="maximum" class="form-step">
            <label for="quantity">参观人数</label>
            <input id="quantity" v-model.number="quantity" type="number" min="1" :max="maximum" required>
            <p class="field-hint">此场次本次最多可约 {{ maximum }} 人。</p>
          </div>
          <button class="visit-action" :disabled="!maximum || loading || submitting || !!slotsError">下一步</button>
        </form>
        <form v-if="reviewing" @submit.prevent="reserve">
          <dl class="summary">
            <dt>参观时间</dt><dd>{{ chosenSlot && formatSlot(chosenSlot.starts_at) }}</dd>
            <dt>参观人数</dt><dd>{{ quantity }} 人</dd>
          </dl>
          <div class="form-actions">
            <button class="visit-action" :disabled="submitting">{{ submitting ? '正在提交…' : '确认预约' }}</button>
            <button class="secondary-action" type="button" :disabled="submitting" @click="reviewing = false">返回修改</button>
          </div>
        </form>
        <p v-if="submissionError" class="error" role="alert">{{ submissionError }}</p>
      </section>
      <aside class="booking-panel booking-lookup">
        <h2>已有预约？</h2>
        <p>登录后可查看你的参观时间和人数。</p>
        <a class="visit-action" href="/my-reservations/">查看我的预约</a>
      </aside>
    </div>
    <div v-else class="account-layout container">
      <section class="booking-panel">
        <div class="account-heading">
          <h2>{{ accountName ? accountName + ' 的预约记录' : '预约记录' }}</h2>
          <button v-if="accountName" class="secondary-action" :disabled="signingOut" @click="signOut">退出登录</button>
        </div>
        <p v-if="accountLoading" role="status">正在加载预约…</p>
        <div v-if="accountError">
          <p class="error" role="alert">{{ accountError }}</p>
          <button class="secondary-action" @click="loadAccount">重新加载</button>
        </div>
        <template v-if="!accountLoading && accountName">
          <p v-if="justBooked" class="result" role="status">预约成功，已保存到我的预约。</p>
          <p v-if="!reservations.length">暂无预约记录。</p>
          <ul v-else class="reservation-list">
            <li v-for="reservation in reservations" :key="reservation.code">
              <strong>{{ formatSlot(reservation.starts_at) }} · {{ reservation.quantity }} 人</strong>
              <p>预约编号 <code>{{ reservation.code }}</code></p>
            </li>
          </ul>
          <a class="visit-action" href="/booking/">预约参观</a>
        </template>
      </section>
    </div>
  </main>
</template>

<style scoped>
.booking-layout {
  display: grid;
  grid-template-columns: minmax(0, 1.55fr) minmax(0, 1fr);
  align-items: start;
  gap: clamp(1rem, 3vw, 1.75rem);
  padding-block: clamp(1.5rem, 4vw, 3rem);
}
.booking-panel {
  min-width: 0;
  background: white;
  padding: clamp(1.25rem, 4vw, 2rem);
  border: 1px solid #e0eaf1;
  border-radius: 1rem;
  box-shadow: 0 10px 32px -20px #15426866;
}
.booking-panel h2 { margin-bottom: 1.25rem; color: #153a59; font-size: 1.35rem; }
.booking-lookup { box-shadow: none; }
.booking-lookup .visit-action { margin-top: 1rem; }
.account-layout { padding-block: 2rem; }
.account-heading { display: flex; align-items: baseline; justify-content: space-between; gap: .75rem; }
.reservation-list { list-style: none; margin-block: 1rem; }
.reservation-list li { padding: .85rem 0; border-bottom: 1px solid #e0eaf1; }
.reservation-list p { color: #47647d; font-size: .9rem; margin-top: .35rem; }
.account-layout .visit-action { margin-top: 1rem; }
fieldset { border: 0; min-width: 0; }
label, legend { display: block; font-weight: 600; margin-bottom: .4rem; }
.form-step { margin-bottom: 1.15rem; }
.choices { display: flex; flex-wrap: wrap; gap: .55rem; }
.choice { position: relative; margin: 0; }
.choice input { position: absolute; inset: 0; width: 100%; height: 100%; opacity: 0; cursor: pointer; }
.choice span { display: grid; place-content: center; min-height: 3rem; padding: .4rem .8rem; text-align: center; border: 1px solid #a1b4c5; border-radius: .5rem; }
.choice small { color: #47647d; font-weight: 400; }
.choice input:checked + span { color: #154d83; background: #e9f3fd; border-color: #2166ae; }
.choice input:focus-visible + span { outline: 3px solid #1872c8; outline-offset: 2px; }
.choice input:disabled { cursor: default; }
.choice input:disabled + span { color: #596979; background: #f1f4f6; }
.field-hint { color: #47647d; font-size: .9rem; }
.form-step #quantity { max-width: 8rem; margin-bottom: .3rem; }
.summary { display: grid; grid-template-columns: auto 1fr; gap: .6rem 1.25rem; padding: 1rem; margin-bottom: 1.2rem; background: #eef6fd; border-radius: .5rem; }
.summary dt { font-weight: 600; }
.form-actions { display: flex; flex-wrap: wrap; gap: .75rem; }
.secondary-action { border: 0; background: none; color: #194c7a; text-decoration: underline; text-underline-offset: .2em; }
input:not([type="radio"]), button { font: inherit; min-height: 2.75rem; }
input:not([type="radio"]) {
  display: block;
  width: 100%;
  color: #1a3449;
  background: #fff;
  border: 1px solid #a1b4c5;
  border-radius: .5rem;
  padding: .5rem .7rem;
  margin-bottom: 1rem;
}
button { cursor: pointer; }
button:disabled { opacity: .55; cursor: default; }
.booking-lookup .visit-action { background: #e9f3fd; color: #194c7a; }
.booking-lookup .visit-action:hover { background: #d7e9fb; }
.result { background: #eaf5ff; border-radius: .65rem; padding: .85rem; margin-top: 1rem; }
.result p { margin-top: .4rem; }
code { display: block; overflow-wrap: anywhere; user-select: all; }
.error { color: #962c2c; margin-top: .75rem; }
@media (max-width: 680px) { .booking-layout { grid-template-columns: minmax(0, 1fr); } }
</style>
