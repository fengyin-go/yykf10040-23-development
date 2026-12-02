<template>
  <div v-if="open" class="modal-backdrop" data-testid="workflow-modal" @click.self="emit('close')">
    <form class="modal workflow-modal" @submit.prevent="submit">
      <h3>{{ mode === 'backfill' ? '首盘补录（断网后下一班补录开工）' : '凭钢筋浇筑放行回执开工确认' }}</h3>
      <p class="modal-hint" v-if="mode === 'backfill'">
        须按当班浇筑记录填写监理与浇筑员<strong>共同签认</strong>的部位、实际入模时点和原放行号；
        只有旧回执或只填一个过去日期不能证明已开工。补录核验首盘发生在原放行有效期内后，
        核销实际使用的原钢筋记录（如 R10），重复提交只记一次。
      </p>
      <p class="modal-hint" v-else>
        浇筑员在开工确认时交出监理签发的放行回执；系统核验同一施工段、回执有效且钢筋验收已确认后核销。
      </p>

      <label class="create-field">
        <span>砼浇筑记录（施工段/部位）</span>
        <select v-model="form.concreteId" data-testid="workflow-concrete" @change="onConcreteChange">
          <option value="" disabled>请选择本笔浇筑记录</option>
          <option v-for="row in concretes" :key="String(row.id)" :value="row.id">
            {{ row['登记编号'] }} · {{ row['施工段'] || row['浇筑部位'] }} · {{ row.status }}
          </option>
        </select>
      </label>

      <label class="create-field">
        <span>原放行号（钢筋浇筑放行回执编号）</span>
        <select v-model="form.receiptNo" data-testid="workflow-receipt" @change="onReceiptChange">
          <option value="" disabled>请选择交出的放行回执</option>
          <option v-for="r in receipts" :key="String(r.id)" :value="r['回执编号']">
            {{ r['回执编号'] }} · {{ r['施工段'] }} · 钢筋 {{ r['钢筋编号'] }} · {{ r['回执状态'] }}
          </option>
        </select>
      </label>

      <div v-if="selectedReceipt" class="receipt-info" data-testid="workflow-receipt-info">
        <div><span>施工段</span><b>{{ selectedReceipt['施工段'] }}</b></div>
        <div><span>依据钢筋</span><b>{{ selectedReceipt['钢筋编号'] }}（{{ selectedReceipt.rebar_status || selectedReceipt['钢筋状态快照'] || '—' }}）</b></div>
        <div><span>有效期</span><b>{{ selectedReceipt['有效期起'] }} ～ {{ selectedReceipt['有效期止'] }}</b></div>
        <div><span>签发/签收</span><b>{{ selectedReceipt['监理签发人'] }} / {{ selectedReceipt['浇筑员签收人'] || '—' }}</b></div>
        <p v-if="segmentWarning" class="warn-text" data-testid="workflow-segment-warning">{{ segmentWarning }}</p>
        <p v-if="selectedReceipt.blocker" class="warn-text" data-testid="workflow-blocker">{{ selectedReceipt.blocker }}</p>
      </div>

      <div class="field-grid">
        <label class="create-field">
          <span>实际入模时点 <em v-if="mode === 'backfill'" class="req">（必填）</em></span>
          <input v-model="form.placeTime" type="datetime-local" data-testid="workflow-time" />
        </label>
        <label class="create-field">
          <span>当班浇筑记录编号</span>
          <input v-model="form.shiftNo" data-testid="workflow-shift" placeholder="如 ZB-G12-20261201-夜班" />
        </label>
        <label class="create-field">
          <span>监理签认人 <em v-if="mode === 'backfill'" class="req">（必填）</em></span>
          <input v-model="form.supervisor" data-testid="workflow-supervisor" placeholder="现场共同签认的监理" />
        </label>
        <label class="create-field">
          <span>浇筑员签认人 <em v-if="mode === 'backfill'" class="req">（必填）</em></span>
          <input v-model="form.pourer" data-testid="workflow-pourer" placeholder="现场共同签认的浇筑员" />
        </label>
        <label class="create-field grid-full">
          <span>签认部位 <em v-if="mode === 'backfill'" class="req">（必填）</em></span>
          <input v-model="form.location" data-testid="workflow-location" placeholder="双方签认的浇筑部位" />
        </label>
      </div>

      <p v-if="message" class="workflow-message" :class="ok ? 'ok-text' : 'error-text'"
         role="alert" data-testid="workflow-message">{{ message }}</p>

      <div class="page-actions">
        <button class="btn" type="button" data-testid="workflow-cancel" @click="emit('close')">
          {{ ok ? '关闭' : '取消' }}
        </button>
        <button class="btn primary" type="submit" data-testid="submit-workflow" :disabled="submitting || ok">
          {{ submitting ? '提交中…' : mode === 'backfill' ? '提交首盘补录' : '确认开工并核销' }}
        </button>
      </div>
    </form>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import { listEntries } from '@/api/backend-service'
import {
  backfillFirstPour,
  listReceipts,
  startWithReceipt,
  type ReceiptRow,
} from '@/api/release'
import type { EntryRow } from '@/data/types'

const props = defineProps<{
  open: boolean
  mode: 'start' | 'backfill'
  presetConcreteId?: number | null
  presetReceiptNo?: string | null
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'saved', result: { ok: boolean; message: string }): void
}>()

const concretes = ref<EntryRow[]>([])
const receipts = ref<ReceiptRow[]>([])
const submitting = ref(false)
const message = ref('')
const ok = ref(false)

const form = ref({
  concreteId: '' as number | '',
  receiptNo: '',
  placeTime: '',
  shiftNo: '',
  supervisor: '',
  pourer: '',
  location: '',
})

function raw(row: EntryRow | undefined, key: string): unknown {
  return row ? (row as Record<string, unknown>)[key] : undefined
}

function toLocalInput(value: unknown): string {
  const text = String(value ?? '').trim()
  if (!text) return ''
  return text.replace(' ', 'T').slice(0, 16)
}

function nowLocalInput(): string {
  const d = new Date()
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

const selectedConcrete = computed(() =>
  concretes.value.find((row) => Number(row.id) === Number(form.value.concreteId)) ?? null,
)
const selectedReceipt = computed(() =>
  receipts.value.find((r) => r['回执编号'] === form.value.receiptNo) ?? null,
)

const segmentWarning = computed(() => {
  const c = selectedConcrete.value
  const r = selectedReceipt.value
  if (!c || !r) return ''
  const cSeg = String(raw(c, '施工段') || raw(c, '浇筑部位') || '').trim()
  const rSeg = String(r['施工段'] || '').trim()
  if (cSeg && rSeg && cSeg !== rSeg) {
    return `提醒：浇筑记录部位「${cSeg}」与回执施工段「${rSeg}」不一致，提交后将被拒绝（跨段证据不能核销）。`
  }
  return ''
})

function prefillFromConcrete(row: EntryRow | undefined) {
  if (!row) return
  if (props.mode === 'backfill') {
    form.value.placeTime = toLocalInput(raw(row, '现场首盘时点') || raw(row, '首盘时点'))
    form.value.supervisor = String(raw(row, '现场监理签认') || raw(row, '监理签认') || '')
    form.value.pourer = String(raw(row, '现场浇筑员签认') || raw(row, '浇筑员签认') || '')
    form.value.location = String(raw(row, '现场签认部位') || raw(row, '签认部位') || raw(row, '浇筑部位') || '')
    form.value.shiftNo = String(raw(row, '当班浇筑记录编号') || raw(row, '现场当班记录编号') || '')
    const paperReceipt = String(raw(row, '现场原放行号') || raw(row, '原放行号') || raw(row, '关联回执编号') || '')
    if (paperReceipt && !form.value.receiptNo) form.value.receiptNo = paperReceipt
  } else {
    form.value.placeTime = nowLocalInput()
    form.value.location = String(raw(row, '浇筑部位') || '')
    form.value.shiftNo = String(raw(row, '当班浇筑记录编号') || '')
    const linked = String(raw(row, '原放行号') || raw(row, '关联回执编号') || '')
    if (linked && !form.value.receiptNo) form.value.receiptNo = linked
  }
}

function onConcreteChange() {
  message.value = ''
  ok.value = false
  prefillFromConcrete(selectedConcrete.value ?? undefined)
  // 若回执与浇筑段匹配且该回执有拟用浇筑，不强制；保持用户选择。
}

function onReceiptChange() {
  message.value = ''
  ok.value = false
  const r = selectedReceipt.value
  if (!r) return
  if (props.mode === 'start') {
    form.value.supervisor = form.value.supervisor || String(r['监理签发人'] || '')
    form.value.pourer = form.value.pourer || String(r['浇筑员签收人'] || '')
  }
}

async function loadOptions() {
  const [concretePage, receiptPage] = await Promise.all([
    listEntries('concrete'),
    listReceipts(),
  ])
  concretes.value = concretePage.items
  receipts.value = receiptPage.items
}

watch(
  () => props.open,
  async (open) => {
    if (!open) return
    message.value = ''
    ok.value = false
    submitting.value = false
    form.value = {
      concreteId: props.presetConcreteId ?? '',
      receiptNo: props.presetReceiptNo ?? '',
      placeTime: '',
      shiftNo: '',
      supervisor: '',
      pourer: '',
      location: '',
    }
    try {
      await loadOptions()
    } catch (error) {
      message.value = error instanceof Error ? error.message : '办理数据读取失败'
      return
    }
    if (props.presetConcreteId) {
      const row = concretes.value.find((r) => Number(r.id) === Number(props.presetConcreteId))
      prefillFromConcrete(row)
    }
    if (props.presetReceiptNo) {
      form.value.receiptNo = props.presetReceiptNo
    } else if (!form.value.receiptNo && props.presetConcreteId) {
      const row = concretes.value.find((r) => Number(r.id) === Number(props.presetConcreteId))
      const paperReceipt = String(
        raw(row, '现场原放行号') || raw(row, '原放行号') || raw(row, '关联回执编号') || '',
      )
      if (paperReceipt) form.value.receiptNo = paperReceipt
    }
    if (props.mode === 'start' && !form.value.placeTime) form.value.placeTime = nowLocalInput()
  },
)

async function submit() {
  submitting.value = true
  message.value = ''
  try {
    const payload = {
      concrete_id: form.value.concreteId === '' ? null : Number(form.value.concreteId),
      回执编号: form.value.receiptNo,
      实际入模时点: form.value.placeTime.replace('T', ' '),
      监理签认人: form.value.supervisor,
      浇筑员签认人: form.value.pourer,
      签认部位: form.value.location,
      当班浇筑记录编号: form.value.shiftNo,
    }
    const result =
      props.mode === 'backfill'
        ? await backfillFirstPour(payload)
        : await startWithReceipt(payload)
    message.value = result.message
    ok.value = result.ok
    if (result.ok) emit('saved', { ok: true, message: result.message })
  } catch (error) {
    message.value = error instanceof Error ? error.message : '提交失败'
    ok.value = false
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.modal-hint {
  font-size: 12px;
  color: var(--muted, #667085);
  background: #f8fafc;
  border: 1px solid var(--border, #e4e7ec);
  border-radius: 8px;
  padding: 8px 10px;
  margin: 0 0 12px;
  line-height: 1.6;
}
.field-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0 12px;
}
.grid-full {
  grid-column: 1 / -1;
}
.create-field select {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid var(--border, #e4e7ec);
  border-radius: 6px;
  padding: 8px;
  font-size: 13px;
  background: #fff;
}
.receipt-info {
  border: 1px solid var(--border, #e4e7ec);
  border-radius: 8px;
  padding: 8px 12px;
  margin-bottom: 12px;
  background: #f6f8f6;
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 4px 12px;
  font-size: 12px;
}
.receipt-info span {
  color: var(--muted, #667085);
  margin-right: 6px;
}
.receipt-info p {
  grid-column: 1 / -1;
  margin: 4px 0 0;
  line-height: 1.5;
}
.req {
  color: #b42318;
  font-style: normal;
}
.warn-text {
  color: #b54708;
}
.workflow-message {
  font-size: 13px;
  line-height: 1.6;
  margin: 8px 0;
  padding: 8px 10px;
  border-radius: 8px;
}
.ok-text {
  color: #067647;
  background: #ecfdf3;
  border: 1px solid #abefc6;
}
.error-text {
  color: #b42318;
  background: #fef3f2;
  border: 1px solid #fecdca;
}
@media (max-width: 640px) {
  .field-grid,
  .receipt-info {
    grid-template-columns: 1fr;
  }
}
</style>
