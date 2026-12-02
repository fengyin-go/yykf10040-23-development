<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记{{ meta.entity }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出{{ meta.name }}清单
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item">
        {{ item.status }}：{{ item.count }}
      </span>
    </p>

    <div v-if="meta.key === 'rebar' && rebarSyncTodos.length" class="sync-todo" data-testid="rebar-sync-todo">
      <h4>钢筋验收待办 · 首盘实办已同步</h4>
      <ul>
        <li
          v-for="row in rebarSyncTodos"
          :key="String(row.id)"
          :data-testid="`rebar-todo-${row.id}`"
        >
          <b>{{ row['登记编号'] }}</b>（{{ row['施工段'] || row['验收部位'] }}）：{{ syncText(row) }}
          <RouterLink class="link" to="/release" data-testid="goto-release-from-rebar">前往放行办理查证据</RouterLink>
        </li>
      </ul>
    </div>
    <div v-else-if="meta.key === 'concrete'" class="sync-todo hint" data-testid="concrete-release-hint">
      砼浇筑凭<b>钢筋浇筑放行回执</b>核销：在行内点「凭回执开工」交出回执，或对断网首盘点「首盘补录」凭双方签认补记；
      回执签发与找回在 <RouterLink class="link" to="/release">放行办理</RouterLink>。
    </div>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th v-if="showLinkColumn">放行联动</th>
          <th>当前状态</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
          <td v-if="showLinkColumn" class="link-cell" :data-testid="`link-cell-${row.id}`">
            <template v-if="meta.key === 'concrete'">
              <span v-if="row['原放行号']" class="badge badge-history" :title="`已凭 ${row['原放行号']} 核销`">
                已核销 {{ row['原放行号'] }}
              </span>
              <span v-else-if="row['关联回执编号']" class="badge badge-warn">待开工 {{ row['关联回执编号'] }}</span>
              <span v-else>—</span>
              <div v-if="row['首盘时点']" class="cell-muted">首盘 {{ row['首盘时点'] }}</div>
            </template>
            <template v-else>
              <span v-if="row['历史补件']" class="badge badge-history">历史补件</span>
              <span v-else-if="row['首盘实办']" class="badge badge-ok">首盘已同步</span>
              <span v-else-if="row.status === '已撤回'" class="badge badge-warn">已退回</span>
              <span v-else>—</span>
              <div v-if="syncTime(row)" class="cell-muted">{{ syncTime(row) }}</div>
            </template>
          </td>
          <td>{{ row.status }}</td>
          <td class="row-actions">
            <button
              v-for="action in meta.actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="runAction(action, row)"
            >
              {{ action }}
            </button>
            <template v-if="meta.key === 'concrete'">
              <button
                class="link workflow-link"
                type="button"
                :data-testid="`workflow-start-${row.id}`"
                @click="openWorkflow('start', row)"
              >
                凭回执开工
              </button>
              <button
                class="link workflow-link"
                type="button"
                :data-testid="`workflow-backfill-${row.id}`"
                @click="openWorkflow('backfill', row)"
              >
                首盘补录
              </button>
            </template>
            <template v-if="meta.key === 'rebar' && row.status === '已确认'">
              <button
                class="link workflow-link"
                type="button"
                :data-testid="`issue-release-${row.id}`"
                @click="goIssueRelease(row)"
              >
                签发放行回执
              </button>
            </template>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 2 + (showLinkColumn ? 1 : 0)" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table></div>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" :required="meta.fields.slice(0, 3).includes(field)" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <ReleaseWorkflowModal
      :open="wf.open"
      :mode="wf.mode"
      :preset-concrete-id="wf.concreteId"
      @close="wf.open = false"
      @saved="reload"
    />

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import {
  createEntry,
  downloadEntries,
  listEntries,
  moduleMeta,
  runAction as applyAction,
} from '@/api/backend-service'
import ReleaseWorkflowModal from '@/components/ReleaseWorkflowModal.vue'
import type { EntryRow } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const router = useRouter()
const meta = moduleMeta(props.moduleKey)
const rows = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = meta.fields.slice(0, 3)
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})

const showLinkColumn = computed(
  () => props.moduleKey === 'concrete' || props.moduleKey === 'rebar',
)

const wf = ref<{ open: boolean; mode: 'start' | 'backfill'; concreteId: number | null }>({
  open: false,
  mode: 'start',
  concreteId: null,
})

function recordValue(row: EntryRow, key: string): unknown {
  return (row as Record<string, unknown>)[key]
}

function syncTime(row: EntryRow): string {
  const sync = recordValue(row, '首盘实办') as { 首盘时点?: string } | null | undefined
  return String(row['首盘时点'] ?? sync?.['首盘时点'] ?? '').trim()
}

function syncText(row: EntryRow): string {
  const sync = recordValue(row, '首盘实办') as Record<string, string> | null | undefined
  if (!sync) return ''
  return `首盘 ${sync['首盘时点'] ?? ''} 已按原放行号 ${sync['原放行号'] ?? ''} 核销（${sync['办理方式'] ?? ''}）`
}

const rebarSyncTodos = computed(() =>
  rows.value.filter((row) => Boolean(recordValue(row, '首盘实办'))),
)

function openWorkflow(mode: 'start' | 'backfill', row: EntryRow) {
  wf.value = { open: true, mode, concreteId: Number(row.id) }
}

function goIssueRelease(row: EntryRow) {
  void router.push({ path: '/release', query: { rebar: String(row.id) } })
}

const stats = computed(() => [
  { label: meta.metrics[0], value: total.value },
  { label: meta.metrics[1], value: rows.value.filter((row) => row.status === meta.statuses[1]).length },
  {
    label: meta.metrics[2],
    value: rows.value.filter((row) => row.status === (meta.statuses.includes('已确认') ? '已确认' : meta.statuses[meta.statuses.length - 1])).length,
  },
])
const statusSummary = computed(() =>
  meta.statuses.map((status) => ({
    status,
    count: rows.value.filter((row) => String(row.status) === status).length,
  })),
)

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  errorMessage.value = ''
  try {
    await downloadEntries(meta.key, filters.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(meta.fields.map((field) => [field, '']))
  errorMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createEntry(meta.key, createValues.value)
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    creating.value = false
  }
}

async function runAction(action: string, row: EntryRow) {
  errorMessage.value = ''
  try {
    const result = await applyAction(meta.key, Number(row.id), action)
    if (!result.ok) throw new Error(result.message)
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

let requestNumber = 0
async function reload() {
  const current = ++requestNumber
  errorMessage.value = ''
  try {
    const payload = await listEntries(meta.key, filters.value)
    if (current !== requestNumber) return
    rows.value = payload.items
    total.value = payload.total
  } catch (error) {
    if (current === requestNumber) errorMessage.value = error instanceof Error ? error.message : '业务列表读取失败'
  }
}

onMounted(reload)
</script>
