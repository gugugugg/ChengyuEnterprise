import { ref } from 'vue'
import { isCancelled } from './rpc'

export type AlertTone = 'good' | 'error' | 'notice'
interface Notice {
  key: number
  tone: AlertTone
  text: string
  detail?: string
}
let seq = 0
export const notices = ref<Notice[]>([])

export function dismiss(key: number) {
  notices.value = notices.value.filter(n => n.key !== key)
}

export function notify(text: string, detail?: string, tone: AlertTone = 'good') {
  const key = ++seq
  notices.value.push({ key, tone, text, detail })
  window.setTimeout(() => dismiss(key), tone === 'error' ? 7000 : 3800)
}

export function errorMessage(e: unknown) {
  return e instanceof Error ? e.message : String(e)
}

export function showError(e: unknown) {
  if (!isCancelled(e)) notify(errorMessage(e), '', 'error')
}

export function useAction() {
  const working = ref(false)
  const reason = ref('')
  async function perform<T>(fn: () => Promise<T>, inline = false) {
    if (working.value) return
    working.value = true
    reason.value = ''
    try {
      return await fn()
    } catch (e) {
      if (!isCancelled(e)) {
        reason.value = errorMessage(e)
        if (!inline) showError(e)
      }
    } finally {
      working.value = false
    }
  }
  return { working, reason, perform }
}
