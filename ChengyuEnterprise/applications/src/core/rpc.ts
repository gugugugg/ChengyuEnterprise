import { ref } from 'vue'

export type Scalar = string | number | boolean | undefined | null
export type Query = Record<string, Scalar>
export interface Page<T> {
  items: T[]
  page: number
  limit: number
  total: number
}

export const requests = ref(0)

export class OperationError extends Error {
  constructor(readonly status: number, message: string) {
    super(message)
    this.name = 'OperationError'
  }
}

export function queryString(query: Query) {
  const fields = new URLSearchParams()
  for (const [key, raw] of Object.entries(query)) {
    if (raw === null || raw === undefined || raw === '') continue
    fields.set(key, typeof raw === 'boolean' ? (raw ? '1' : '0') : String(raw))
  }
  const value = fields.toString()
  return value ? '?' + value : ''
}

export function doc(collection: string, key: string, operation?: string) {
  return collection + '/' + encodeURIComponent(key) + (operation ? '/' + operation : '')
}

async function call<T>(path: string, init: RequestInit): Promise<T> {
  requests.value += 1
  try {
    const reply = await fetch('/api/' + path, {
      ...init,
      headers: {
        'Accept': 'application/json',
        ...(init.body ? { 'Content-Type': 'application/json; charset=utf-8' } : {}),
      },
    })
    if (reply.status === 204) return undefined as T
    const result = await reply.json() as {data: T; error?: string}
    if (!reply.ok) throw new OperationError(reply.status, result.error || reply.statusText)
    return result.data
  } catch (e) {
    if (isCancelled(e) || e instanceof OperationError) throw e
    const message = init.method === 'POST'
      ? '未收到营业服务回单，请先查询单据状态。'
      : '营业服务未连接，请重新加载。'
    throw new OperationError(0, message)
  } finally {
    requests.value -= 1
  }
}

export function isCancelled(value: unknown) {
  return value instanceof Error && value.name === 'AbortError'
}

export function get<T>(path: string, query: Query = {}, signal?: AbortSignal) {
  return call<T>(path + queryString(query), { method: 'GET', signal })
}

export function post<T>(path: string, values: object = {}) {
  return call<T>(path, { method: 'POST', body: JSON.stringify(values) })
}

export async function* readPages<T>(path: string, criteria: Query, signal?: AbortSignal) {
  let page = 1
  let read = 0
  let result: Page<T>
  do {
    result = await get<Page<T>>(path, {...criteria, page, limit: 300}, signal)
    read += result.items.length
    yield result
    page++
  } while (result.items.length && read < result.total)
}
