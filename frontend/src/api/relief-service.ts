/** 赤潮解除核验接口封装：观测录入/更正、核验请求、受理、航次确认页。 */
import { request } from './client'

async function postJson<T = unknown>(path: string, body: Record<string, unknown>): Promise<T> {
  const response = await request(path, {
    method: 'POST',
    body: JSON.stringify(body),
  })
  const payload = await response.json()
  if (!response.ok) {
    throw new Error(payload?.detail ?? `接口返回 ${response.status}`)
  }
  return payload as T
}

async function getJson<T = unknown>(path: string): Promise<T> {
  const response = await request(path)
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    throw new Error(payload?.detail ?? `接口返回 ${response.status}`)
  }
  return (await response.json()) as T
}

export type Observation = {
  id: number
  观测日期: string
  观测海域: string
  藻密度: string
  合格: boolean
  已更正: boolean
  观测人?: string
  更正说明?: string
  更正自?: number
}

export type ReliefReceipt = {
  回执编号: string
  结果: string
  依据观测: Array<{ 观测日期: string; 观测海域: string; 藻密度: string; 观测记录id: number }>
  合格观测日期: string[]
  合格观测日期数: number
  请求编号: string
  关联航次编号?: string
  核验人: string
  核验时间: string
  意见?: string
}

export type ReliefRequest = {
  请求编号: string
  赤潮记录: number
  状态: string
  提交人: string
  提交时间: string
  计划复采日期?: string
  关联航次编号?: string
  关联航次id?: number
  回执编号?: string | null
  意见?: string
}

export type ReliefCase = {
  赤潮记录: { id: number; 发生海域: string; 优势藻种: string; status: string }
  观测列表: Observation[]
  合格观测日期: string[]
  核验请求: ReliefRequest[]
  回执列表: ReliefReceipt[]
  生效回执编号?: string | null
  复采安排?: {
    请求编号: string
    航次id: number
    航次编号: string
    计划复采日期?: string
    状态: string
    处置结果?: string | null
  }
}

export type VoyageConfirmationTask = {
  赤潮记录: number
  发生海域: string
  优势藻种: string
  请求编号: string
  请求状态: string
  计划复采日期?: string
  领取状态: string
  处置结果?: string | null
  合格观测日期: string[]
  合格观测日期数: number
  核验就绪: boolean
  复采判定: string
  处置提示: string
  生效回执: ReliefReceipt | null
}

export type VoyageConfirmation = {
  航次id: number
  航次编号: string
  调查海域: string
  航次状态: string
  复采任务: VoyageConfirmationTask[]
  安全任务: Array<{ 类型: string; 内容: string; 确认时间: string }>
}

export function getReliefCase(rtId: number): Promise<ReliefCase> {
  return getJson(`/api/red-tide-relief/cases/${rtId}`)
}

export function addObservation(
  rtId: number,
  body: { 观测日期: string; 藻密度: string; 观测海域?: string; 观测人?: string },
): Promise<{ ok: boolean; message: string }> {
  return postJson(`/api/red-tide-relief/cases/${rtId}/observations`, body)
}

export function correctObservation(
  rtId: number,
  obsId: number,
  body: { 新藻密度: string; 更正说明?: string },
): Promise<{ ok: boolean; message: string }> {
  return postJson(`/api/red-tide-relief/cases/${rtId}/observations/${obsId}/correction`, body)
}

export function submitReliefRequest(
  rtId: number,
  body: { 计划复采日期?: string; 提交人?: string; 备注?: string },
): Promise<{ ok: boolean; message: string }> {
  return postJson(`/api/red-tide-relief/cases/${rtId}/requests`, body)
}

export function reviewReliefRequest(
  requestId: string,
  body: { 结论: string; 核验人?: string; 意见?: string },
): Promise<{ ok: boolean; message: string }> {
  return postJson(`/api/red-tide-relief/requests/${requestId}/review`, body)
}

export function getVoyageConfirmation(voyageId: number): Promise<VoyageConfirmation> {
  return getJson(`/api/red-tide-relief/voyages/${voyageId}/confirmation`)
}
