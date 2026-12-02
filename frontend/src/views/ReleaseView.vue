<template>
  <section class="page release-page" data-module="release">
    <header class="page-head">
      <div>
        <h2>放行办理</h2>
        <p class="page-desc">
          监理凭同一施工段已签认的钢筋验收签发可找回的钢筋浇筑放行回执；浇筑员开工时交出回执。
          断网先浇的首盘，凭当班记录上监理与浇筑员共同签认的部位、实际入模时点和原放行号，
          在下一班补录核销——真实首盘不按线上退回丢弃，跨段证据不得核销。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-issue" type="button" @click="openIssue">
          签发放行回执
        </button>
        <button class="btn" data-testid="release-refresh" type="button" @click="loadBoard">刷新</button>
      </div>
    </header>

    <div class="stat-row">
      <article class="stat-card">
        <span class="stat-label">回执总数（持久可查）</span>
        <strong class="stat-value" data-testid="stat-total">{{ board?.receipts.length ?? 0 }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">新放行办理（有效未核销）</span>
        <strong class="stat-value" data-testid="stat-new">{{ board?.new_release.length ?? 0 }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">阻断待接续（原钢筋已退回/待确认）</span>
        <strong class="stat-value warn" data-testid="stat-blocked">{{ blockedCount }}</strong>
      </article>
      <article class="stat-card">
        <span class="stat-label">历史补件（断网首盘补录核销）</span>
        <strong class="stat-value ok" data-testid="stat-history">{{ board?.history_supplements.length ?? 0 }}</strong>
      </article>
    </div>

    <p v-if="pageMessage" class="banner" :class="pageMessageOk ? 'banner-ok' : 'banner-err'"
       role="alert" data-testid="release-message">{{ pageMessage }}</p>

    <div class="board-grid">
      <section class="board-col" data-testid="new-release-board">
        <div class="board-head">
          <h3>新放行办理 <span class="count">{{ board?.new_release.length ?? 0 }}</span></h3>
          <p>已签发、尚未核销的回执。若背后钢筋验收已退回或仍待确认，卡片会给出阻断原因；无实际入模的浇筑须等接续记录有效后重新签发。</p>
        </div>
        <article
          v-for="r in board?.new_release ?? []"
          :key="r.id"
          class="receipt-card"
          :class="{ blocked: !!r.blocker }"
          :data-testid="`receipt-card-${r.id}`"
          :data-segment="r['施工段']"
        >
          <div class="card-title">
            <b data-testid="receipt-no">{{ r['回执编号'] }}</b>
            <span class="badge" :class="r.blocker ? 'badge-warn' : 'badge-ok'">{{ r['回执状态'] }}</span>
          </div>
          <dl class="card-fields">
            <div><dt>施工段</dt><dd>{{ r['施工段'] }}</dd></div>
            <div><dt>钢筋编号</dt><dd>{{ r['钢筋编号'] }}<span class="muted">（{{ r.rebar_status || r['钢筋状态快照'] || '—' }}）</span></dd></div>
            <div><dt>有效期</dt><dd>{{ r['有效期起'] }} ～ {{ r['有效期止'] }}</dd></div>
            <div><dt>签发/签收</dt><dd>{{ r['监理签发人'] }} / {{ r['浇筑员签收人'] || '—' }}</dd></div>
          </dl>
          <p v-if="r.blocker" class="blocker" data-testid="blocker">{{ r.blocker }}</p>
          <div class="card-actions">
            <button class="link" type="button" :data-testid="`start-${r.id}`" @click="openWorkflow('start', r)">凭回执开工</button>
            <button class="link" type="button" :data-testid="`backfill-${r.id}`" @click="openWorkflow('backfill', r)">首盘补录</button>
            <button class="link" type="button" :data-testid="`detail-${r.id}`" @click="openDetail(r)">查看回执</button>
          </div>
        </article>
        <p v-if="board && !board.new_release.length" class="empty-state">暂无待办理回执</p>
      </section>

      <section class="board-col history-col" data-testid="history-board">
        <div class="board-head">
          <h3>历史补件 <span class="count">{{ board?.history_supplements.length ?? 0 }}</span></h3>
          <p>断网期间实际浇过、经监理与浇筑员双方签认并在原有效期内补录核销的首盘。原钢筋编号与首盘时点永久保存，原已退回的 R10 不被线上退回丢弃。</p>
        </div>
        <article
          v-for="r in board?.history_supplements ?? []"
          :key="r.id"
          class="receipt-card history-card"
          :data-testid="`history-card-${r.id}`"
          :data-segment="r['施工段']"
        >
          <div class="card-title">
            <b>{{ r['回执编号'] }}</b>
            <span class="badge badge-history">历史补件</span>
          </div>
          <dl class="card-fields">
            <div><dt>施工段</dt><dd>{{ r['施工段'] }}</dd></div>
            <div><dt>实际使用钢筋</dt><dd>{{ r['核销证据']?.['原钢筋编号'] ?? r['钢筋编号'] }}</dd></div>
            <div><dt>首盘时点</dt><dd class="strong" data-testid="history-first-time">{{ r['首盘时点'] }}</dd></div>
            <div><dt>双方签认</dt><dd>{{ r['监理签认'] }} / {{ r['浇筑员签认'] }}</dd></div>
            <div class="wide"><dt>签认部位</dt><dd>{{ r['签认部位'] }}</dd></div>
            <div><dt>核销浇筑</dt><dd>{{ r['核销浇筑编号'] }}</dd></div>
            <div><dt>补录时间</dt><dd>{{ r['补录时间'] }}</dd></div>
          </dl>
          <div class="card-actions">
            <button class="link" type="button" :data-testid="`history-detail-${r.id}`" @click="openDetail(r)">查看补件证据</button>
            <button class="link" type="button" :data-testid="`history-replay-${r.id}`" @click="openWorkflow('backfill', r)">重复提交原补录（幂等核验）</button>
          </div>
        </article>
        <p v-if="board && !board.history_supplements.length" class="empty-state">暂无历史补件</p>
      </section>
    </div>

    <h3 class="ledger-title">放行回执台账 <span class="muted">（全部回执持久留存，可按编号/施工段/钢筋编号找回）</span></h3>
    <form class="filter-bar" @submit.prevent="applyLedgerFilter">
      <label class="filter-item">
        <span>编号 / 施工段 / 钢筋编号</span>
        <input v-model="keyword" data-testid="release-search" placeholder="如 FX-G12-R10-01、G12、R10" />
      </label>
      <label class="filter-item">
        <span>回执状态</span>
        <select v-model="statusFilter" data-testid="release-status">
          <option value="">全部</option>
          <option value="有效">有效</option>
          <option value="已核销">已核销</option>
          <option value="已作废">已作废</option>
        </select>
      </label>
      <button class="btn" data-testid="release-query" type="submit">查询</button>
      <button class="btn ghost" data-testid="release-reset" type="button" @click="resetLedgerFilter">重置</button>
    </form>

    <div class="table-scroll">
      <table class="data-table" data-testid="receipt-table">
        <thead>
          <tr>
            <th>回执编号（原放行号）</th>
            <th>施工段</th>
            <th>钢筋编号</th>
            <th>有效期</th>
            <th>监理签发 / 浇筑员签收</th>
            <th>回执状态</th>
            <th>核销方式 / 首盘时点</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in filteredReceipts" :key="String(r.id)" :data-testid="`ledger-row-${r.id}`">
            <td><b>{{ r['回执编号'] }}</b></td>
            <td>{{ r['施工段'] }}</td>
            <td>{{ r['钢筋编号'] }}</td>
            <td class="nowrap">{{ r['有效期起'] }}<br />～ {{ r['有效期止'] }}</td>
            <td>{{ r['监理签发人'] }}<br />{{ r['浇筑员签收人'] || '—' }}</td>
            <td>
              <span class="badge" :class="statusBadgeClass(r['回执状态'])">{{ r['回执状态'] }}</span>
              <span v-if="r['历史补件']" class="badge badge-history">历史补件</span>
            </td>
            <td>
              <template v-if="r['核销方式']">{{ r['核销方式'] }}<br /><span class="muted">{{ r['首盘时点'] }}</span></template>
              <span v-else class="muted">未核销</span>
            </td>
            <td class="row-actions">
              <button class="link" type="button" :data-testid="`ledger-detail-${r.id}`" @click="openDetail(r)">找回/详情</button>
              <button v-if="r['回执状态'] === '有效'" class="link" type="button"
                      :data-testid="`ledger-start-${r.id}`" @click="openWorkflow('start', r)">开工</button>
              <button v-if="r['回执状态'] === '有效'" class="link" type="button"
                      :data-testid="`ledger-backfill-${r.id}`" @click="openWorkflow('backfill', r)">补录</button>
            </td>
          </tr>
          <tr v-if="!filteredReceipts.length">
            <td colspan="8" class="empty-state">没有匹配的放行回执</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- 签发回执弹窗 -->
    <div v-if="showIssue" class="modal-backdrop" data-testid="issue-modal" @click.self="showIssue = false">
      <form class="modal" @submit.prevent="submitIssue">
        <h3>签发钢筋浇筑放行回执</h3>
        <p class="modal-hint">回执只能来自<strong>相同施工段</strong>且状态为「已确认」的钢筋验收记录；签发后持久留存、可按编号找回。</p>
        <label class="create-field">
          <span>选择已确认的钢筋验收记录</span>
          <select v-model="issueForm.rebarId" data-testid="issue-rebar" @change="onIssueRebarChange">
            <option value="" disabled>请选择钢筋验收（仅已签认生效可签发）</option>
            <option v-for="r in rebarOptions" :key="String(r.id)" :value="r.id" :disabled="r.status !== '已确认'">
              {{ r['登记编号'] }} · {{ r['施工段'] || r['验收部位'] }} · {{ r.status }}
            </option>
          </select>
        </label>
        <div class="field-grid">
          <label class="create-field">
            <span>施工段（必须与钢筋记录一致）</span>
            <input v-model="issueForm.segment" data-testid="issue-segment" placeholder="如 G12" />
          </label>
          <label class="create-field">
            <span>回执编号（留空自动生成）</span>
            <input v-model="issueForm.no" data-testid="issue-no" placeholder="FX-G12-R10-004" />
          </label>
          <label class="create-field">
            <span>有效期起</span>
            <input v-model="issueForm.validFrom" type="datetime-local" data-testid="issue-from" />
          </label>
          <label class="create-field">
            <span>有效期止</span>
            <input v-model="issueForm.validTo" type="datetime-local" data-testid="issue-to" />
          </label>
          <label class="create-field">
            <span>监理签发人</span>
            <input v-model="issueForm.supervisor" data-testid="issue-supervisor" placeholder="如 王建国" />
          </label>
          <label class="create-field">
            <span>浇筑员签收人</span>
            <input v-model="issueForm.pourer" data-testid="issue-pourer" placeholder="如 李铁柱" />
          </label>
          <label class="create-field grid-full">
            <span>附注</span>
            <input v-model="issueForm.note" data-testid="issue-note" placeholder="现场交付、适用浇筑部位等" />
          </label>
        </div>
        <p v-if="issueMessage" class="workflow-message" :class="issueOk ? 'ok-text' : 'error-text'"
           role="alert" data-testid="issue-message">{{ issueMessage }}</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="showIssue = false">取消</button>
          <button class="btn primary" type="submit" data-testid="submit-issue" :disabled="issuing">
            {{ issuing ? '签发中…' : '签发并留存回执' }}
          </button>
        </div>
      </form>
    </div>

    <!-- 回执详情/证据弹窗 -->
    <div v-if="detail" class="modal-backdrop" data-testid="receipt-detail-modal" @click.self="detail = null">
      <div class="modal detail-modal">
        <h3>回执 {{ detail['回执编号'] }} <span class="badge" :class="statusBadgeClass(detail['回执状态'])">{{ detail['回执状态'] }}</span></h3>
        <dl class="detail-grid">
          <template v-for="key in detailFields" :key="key">
            <dt>{{ key }}</dt>
            <dd>{{ displayValue(detail[key]) }}</dd>
          </template>
        </dl>
        <div v-if="detail['核销证据']" class="evidence-box" data-testid="detail-evidence">
          <h4>核销与首盘实办证据（持久保存）</h4>
          <dl class="detail-grid">
            <template v-for="(value, key) in evidenceEntries(detail['核销证据'])" :key="String(key)">
              <dt>{{ String(key) }}</dt>
              <dd>{{ displayValue(value) }}</dd>
            </template>
          </dl>
        </div>
        <div class="page-actions">
          <button class="btn primary" type="button" data-testid="close-detail" @click="detail = null">关闭</button>
        </div>
      </div>
    </div>

    <ReleaseWorkflowModal
      :open="wf.open"
      :mode="wf.mode"
      :preset-concrete-id="wf.concreteId"
      :preset-receipt-no="wf.receiptNo"
      @close="wf.open = false"
      @saved="onWorkflowSaved"
    />
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'

import { listEntries } from '@/api/backend-service'
import ReleaseWorkflowModal from '@/components/ReleaseWorkflowModal.vue'
import {
  fetchReleaseBoard,
  issueReceipt,
  type ReceiptRow,
  type ReleaseBoard,
} from '@/api/release'
import type { EntryRow } from '@/data/types'

const board = ref<ReleaseBoard | null>(null)
const rebarOptions = ref<EntryRow[]>([])
const keyword = ref('')
const statusFilter = ref('')
const appliedKeyword = ref('')
const appliedStatus = ref('')
const pageMessage = ref('')
const pageMessageOk = ref(true)

const showIssue = ref(false)
const issuing = ref(false)
const issueMessage = ref('')
const issueOk = ref(false)
const issueForm = ref({
  rebarId: '' as number | '',
  segment: '',
  no: '',
  validFrom: '',
  validTo: '',
  supervisor: '',
  pourer: '',
  note: '',
})

const detail = ref<ReceiptRow | null>(null)
const wf = ref<{ open: boolean; mode: 'start' | 'backfill'; receiptNo: string | null; concreteId: number | null }>({
  open: false,
  mode: 'start',
  receiptNo: null,
  concreteId: null,
})

const detailFields = [
  '施工段', '钢筋编号', '钢筋验收ID', '钢筋状态快照', '验收部位',
  '签发时间', '有效期起', '有效期止', '监理签发人', '浇筑员签收人',
  '回执状态', '核销方式', '核销浇筑编号', '首盘时点', '监理签认', '浇筑员签认',
  '签认部位', '当班浇筑记录编号', '补录时间', '历史补件', '附注',
]

const blockedCount = computed(
  () => (board.value?.new_release ?? []).filter((r) => !!r.blocker).length,
)

const filteredReceipts = computed<ReceiptRow[]>(() => {
  const kw = appliedKeyword.value.trim().toLowerCase()
  return (board.value?.receipts ?? []).filter((r) => {
    if (appliedStatus.value && r['回执状态'] !== appliedStatus.value) return false
    if (!kw) return true
    const haystack = [
      r['回执编号'], r['施工段'], r['钢筋编号'], r['验收部位'], r['核销浇筑编号'],
    ].map((v) => String(v ?? '').toLowerCase()).join(' ')
    return haystack.includes(kw)
  })
})

function displayValue(value: unknown): string {
  if (value === null || value === undefined || value === '') return '—'
  if (typeof value === 'object') return JSON.stringify(value, null, 2)
  return String(value)
}

function evidenceEntries(evidence: unknown): [string, unknown][] {
  if (!evidence || typeof evidence !== 'object') return []
  return Object.entries(evidence as Record<string, unknown>)
}

function statusBadgeClass(status: string): string {
  if (status === '有效') return 'badge-ok'
  if (status === '已核销') return 'badge-history'
  if (status === '已作废') return 'badge-warn'
  return ''
}

async function loadBoard() {
  try {
    board.value = await fetchReleaseBoard()
  } catch (error) {
    pageMessage.value = error instanceof Error ? error.message : '放行看板读取失败'
    pageMessageOk.value = false
  }
}

async function loadRebarOptions() {
  try {
    const page = await listEntries('rebar')
    rebarOptions.value = page.items
  } catch {
    rebarOptions.value = []
  }
}

function applyLedgerFilter() {
  appliedKeyword.value = keyword.value
  appliedStatus.value = statusFilter.value
}

function resetLedgerFilter() {
  keyword.value = ''
  statusFilter.value = ''
  appliedKeyword.value = ''
  appliedStatus.value = ''
}

function toLocalInput(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

function openIssue() {
  issueForm.value = {
    rebarId: '',
    segment: '',
    no: '',
    validFrom: toLocalInput(new Date(Date.now() + 30 * 60 * 1000)),
    validTo: toLocalInput(new Date(Date.now() + 24 * 60 * 60 * 1000)),
    supervisor: '',
    pourer: '',
    note: '',
  }
  issueMessage.value = ''
  issueOk.value = false
  showIssue.value = true
  void loadRebarOptions()
}

function onIssueRebarChange() {
  const row = rebarOptions.value.find((r) => Number(r.id) === Number(issueForm.value.rebarId))
  if (row) {
    issueForm.value.segment = String(row['施工段'] || row['验收部位'] || '')
    if (!issueForm.value.no) {
      issueForm.value.no = ''
    }
  }
}

async function submitIssue() {
  issueMessage.value = ''
  issueOk.value = false
  if (issueForm.value.rebarId === '') {
    issueMessage.value = '请选择作为放行依据的钢筋验收记录'
    return
  }
  if (!issueForm.value.segment.trim()) {
    issueMessage.value = '请填写施工段，且必须与所选钢筋验收记录一致'
    return
  }
  issuing.value = true
  try {
    const result = await issueReceipt({
      施工段: issueForm.value.segment.trim(),
      钢筋验收ID: String(issueForm.value.rebarId),
      回执编号: issueForm.value.no.trim(),
      有效期起: issueForm.value.validFrom.replace('T', ' '),
      有效期止: issueForm.value.validTo.replace('T', ' '),
      监理签发人: issueForm.value.supervisor.trim(),
      浇筑员签收人: issueForm.value.pourer.trim(),
      附注: issueForm.value.note.trim(),
    })
    issueMessage.value = result.message
    issueOk.value = result.ok
    if (result.ok) {
      pageMessage.value = result.message
      pageMessageOk.value = true
      showIssue.value = false
      await Promise.all([loadBoard(), loadRebarOptions()])
    }
  } catch (error) {
    issueMessage.value = error instanceof Error ? error.message : '签发失败'
  } finally {
    issuing.value = false
  }
}

function openDetail(r: ReceiptRow) {
  detail.value = r
}

function openWorkflow(mode: 'start' | 'backfill', r: ReceiptRow) {
  let concreteId: number | null = r['拟用浇筑ID'] ? Number(r['拟用浇筑ID']) : null
  if (!concreteId && board.value) {
    const match = board.value.concretes.find(
      (c) => String(c['施工段'] || '').trim() === String(r['施工段'] || '').trim(),
    )
    concreteId = match ? Number(match.id) : null
  }
  wf.value = { open: true, mode, receiptNo: r['回执编号'], concreteId }
}

function onWorkflowSaved() {
  void loadBoard()
}

const route = useRoute()

onMounted(async () => {
  await Promise.all([loadBoard(), loadRebarOptions()])
  // 从钢筋验收页「签发放行回执」跳转过来时，自动打开发单弹窗并选中该钢筋记录
  const rebarQuery = route.query.rebar
  if (rebarQuery && rebarOptions.value.some((r) => String(r.id) === String(rebarQuery))) {
    openIssue()
    issueForm.value.rebarId = Number(rebarQuery)
    onIssueRebarChange()
  }
})
</script>

<style scoped>
.banner {
  border-radius: 8px;
  padding: 10px 14px;
  font-size: 13px;
  line-height: 1.6;
  margin-bottom: 12px;
  border: 1px solid;
}
.banner-ok {
  color: #067647;
  background: #ecfdf3;
  border-color: #abefc6;
}
.banner-err {
  color: #b42318;
  background: #fef3f2;
  border-color: #fecdca;
}
.board-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 16px;
  margin-bottom: 20px;
  align-items: start;
}
.board-col {
  background: transparent;
  min-width: 0;
}
.board-head h3,
.ledger-title {
  margin: 0 0 4px;
  font-size: 16px;
}
.board-head p {
  margin: 0 0 10px;
  font-size: 12px;
  color: var(--muted, #667085);
  line-height: 1.6;
}
.count {
  display: inline-block;
  min-width: 22px;
  padding: 0 7px;
  border-radius: 999px;
  background: #e6ede7;
  color: #344e40;
  font-size: 12px;
  text-align: center;
}
.receipt-card {
  background: #fff;
  border: 1px solid var(--border, #e4e7ec);
  border-radius: 10px;
  padding: 12px 14px;
  margin-bottom: 12px;
  box-shadow: 0 1px 2px rgb(16 24 40 / 4%);
}
.receipt-card.blocked {
  border-color: #fecdca;
  background: #fffbfb;
}
.history-card {
  border-color: #abefc6;
  background: #f6fef9;
}
.card-title {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
  font-size: 14px;
}
.card-fields {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px 14px;
  margin: 0;
}
.card-fields div {
  min-width: 0;
}
.card-fields .wide {
  grid-column: 1 / -1;
}
.card-fields dt {
  font-size: 11px;
  color: var(--muted, #667085);
}
.card-fields dd {
  margin: 2px 0 0;
  font-size: 13px;
  word-break: break-all;
}
.card-fields dd.strong {
  color: #067647;
  font-weight: 700;
}
.muted {
  color: var(--muted, #667085);
  font-weight: 400;
  font-size: 12px;
}
.blocker {
  margin: 8px 0 0;
  padding: 8px 10px;
  border-radius: 8px;
  background: #fef3f2;
  border: 1px solid #fecdca;
  color: #b42318;
  font-size: 12px;
  line-height: 1.6;
}
.card-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px dashed var(--border, #e4e7ec);
}
.badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 12px;
  white-space: nowrap;
}
.badge-ok {
  background: #ecfdf3;
  color: #067647;
  border: 1px solid #abefc6;
}
.badge-warn {
  background: #fffaeb;
  color: #b54708;
  border: 1px solid #fedf89;
}
.badge-history {
  background: #eef4ff;
  color: #1849a9;
  border: 1px solid #b2ddff;
  margin-left: 4px;
}
.stat-value.warn {
  color: #b54708;
}
.stat-value.ok {
  color: #067647;
}
.ledger-title {
  margin: 8px 0 10px;
}
.nowrap {
  white-space: nowrap;
}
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
.detail-modal {
  width: min(720px, 100%);
}
.detail-grid {
  display: grid;
  grid-template-columns: 150px 1fr;
  gap: 6px 12px;
  margin: 0 0 12px;
}
.detail-grid dt {
  font-size: 12px;
  color: var(--muted, #667085);
}
.detail-grid dd {
  margin: 0;
  font-size: 13px;
  word-break: break-all;
  white-space: pre-wrap;
}
.evidence-box {
  border: 1px solid #abefc6;
  background: #f6fef9;
  border-radius: 8px;
  padding: 10px 12px;
  margin-bottom: 12px;
}
.evidence-box h4 {
  margin: 0 0 8px;
  font-size: 13px;
  color: #067647;
}
@media (max-width: 900px) {
  .board-grid {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 640px) {
  .field-grid,
  .card-fields,
  .detail-grid {
    grid-template-columns: 1fr;
  }
}
</style>
