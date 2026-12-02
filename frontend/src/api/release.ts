/** 钢筋浇筑放行办理接口封装：回执看板、签发、凭回执开工、断网首盘补录。 */
import { request } from './client'
import type { ActionResult, EntryRow, PageResult } from '@/data/types'
import { fetchJson } from './client'

export type ReceiptStatus = '有效' | '已核销' | '已作废' | string

export interface RedemptionEvidence {
  方式?: string
  原放行号?: string
  原钢筋编号?: string
  施工段?: string
  首盘时点?: string
  签认部位?: string
  监理签认?: string
  浇筑员签认?: string
  当班浇筑记录编号?: string | null
  办理时间?: string
  证据说明?: string
  [key: string]: unknown
}

export interface ReceiptRow {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  回执编号: string
  施工段: string
  钢筋编号: string
  钢筋验收ID?: number | null
  钢筋状态快照?: string
  验收部位?: string
  签发时间?: string
  有效期起?: string
  有效期止?: string
  监理签发人?: string
  浇筑员签收人?: string
  回执状态: ReceiptStatus
  核销方式?: string | null
  首盘时点?: string | null
  监理签认?: string | null
  浇筑员签认?: string | null
  签认部位?: string | null
  当班浇筑记录编号?: string | null
  补录时间?: string | null
  历史补件?: boolean
  核销浇筑ID?: number | null
  核销浇筑编号?: string | null
  核销证据?: RedemptionEvidence | null
  拟用浇筑ID?: number | null
  rebar_status?: string | null
  blocker?: string | null
  linked_concrete?: EntryRow | null
  [key: string]: unknown
}

export interface ReleaseBoard {
  receipts: ReceiptRow[]
  new_release: ReceiptRow[]
  history_supplements: ReceiptRow[]
  online_redemptions: ReceiptRow[]
  rebar_todos: EntryRow[]
  concretes: EntryRow[]
}

export type WorkflowPayload = Record<string, string | number | null | undefined>

export type ReleaseActionResult = ActionResult & { entry?: ReceiptRow | null }

export function fetchReleaseBoard(): Promise<ReleaseBoard> {
  return fetchJson<ReleaseBoard>('/api/release/board')
}

export async function listReceipts(
  filters: Record<string, string> = {},
): Promise<PageResult<ReceiptRow>> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const response = await request(`/api/release?${query.toString()}`)
  if (!response.ok) throw new Error('放行回执读取失败')
  return (await response.json()) as PageResult<ReceiptRow>
}

async function postWorkflow(path: string, body: Record<string, unknown>): Promise<ReleaseActionResult> {
  const response = await request(path, { method: 'POST', body: JSON.stringify(body) })
  let data: ReleaseActionResult | null = null
  try {
    data = (await response.json()) as ReleaseActionResult
  } catch {
    data = null
  }
  if (!response.ok || data === null) {
    throw new Error(`接口返回 ${response.status}，办理未完成`)
  }
  return data
}

/** 监理签发一份可找回的钢筋浇筑放行回执。 */
export function issueReceipt(values: Record<string, string>): Promise<ReleaseActionResult> {
  return postWorkflow('/api/release/issue', values)
}

/** 浇筑员开工确认时交出回执（在线核销）。 */
export function startWithReceipt(payload: WorkflowPayload): Promise<ReleaseActionResult> {
  return postWorkflow('/api/release/start', payload as Record<string, unknown>)
}

/** 断网首盘的下一班补录：凭双方签认证据核销原回执。 */
export function backfillFirstPour(payload: WorkflowPayload): Promise<ReleaseActionResult> {
  return postWorkflow('/api/release/backfill', payload as Record<string, unknown>)
}
