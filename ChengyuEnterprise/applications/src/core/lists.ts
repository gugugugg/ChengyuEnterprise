import { computed, onScopeDispose, ref, shallowRef, toValue, watch, type MaybeRefOrGetter } from 'vue'
import { get, isCancelled, type Page, type Query } from './rpc'
import { errorMessage } from './notices'

type DataPath = MaybeRefOrGetter<string>
type Params = MaybeRefOrGetter<Query>

export function useRead<T>(path: DataPath, filters: Params = {}, enabled: MaybeRefOrGetter<boolean> = true) {
  const data = shallowRef<T>()
  const error = ref('')
  const loading = ref(false)
  let active: AbortController | null = null

  async function refresh() {
    active?.abort()
    if (!toValue(enabled) || !toValue(path)) {
      data.value = undefined
      loading.value = false
      return
    }
    const job = new AbortController()
    active = job
    error.value = ''
    loading.value = true
    try {
      const result = await get<T>(toValue(path), toValue(filters), job.signal)
      if (active === job) data.value = result
      return result
    } catch (e) {
      if (!isCancelled(e)) error.value = errorMessage(e)
      return
    } finally {
      if (active === job) loading.value = false
    }
  }

  watch(() => [toValue(enabled), toValue(path), {...toValue(filters)}], () => {
    data.value = undefined
    refresh()
  }, {immediate: true})
  onScopeDispose(() => active?.abort())
  return {data, error, loading, refresh}
}

export function useList<T>(path: DataPath, filters: Params = {}, options: {
  size?: number
  enabled?: MaybeRefOrGetter<boolean>
} = {}) {
  const page = ref(1)
  const size = ref(options.size || 30)
  const search = ref('')
  const q = ref('')
  let timer: number
  watch(search, value => {
    window.clearTimeout(timer)
    timer = window.setTimeout(() => { q.value = value.trim() }, 240)
  })
  onScopeDispose(() => window.clearTimeout(timer))
  function find() {
    window.clearTimeout(timer)
    q.value = search.value.trim()
    page.value = 1
  }
  const params = computed<Query>(() => ({
    ...(q.value && { q: q.value }),
    ...toValue(filters),
    limit: size.value
  }))
  watch([() => toValue(path), params], () => { page.value = 1 }, {flush: 'sync'})
  const source = useRead<Page<T>>(path, () => ({
    ...params.value,
    page: page.value
  }), options.enabled)
  const items = computed(() => source.data.value?.items || [])
  const total = computed(() => source.data.value?.total || 0)
  const pages = computed(() => Math.max(1, Math.ceil(total.value / size.value)))
  watch(source.data, result => {
    if (result && result.page > pages.value) page.value = pages.value
  })
  return {
    ...source, items, total, pages,
    search, q, page, size, find, params,
  }
}

export function useSelection<T extends {id: string}>() {
  const selection = shallowRef<Map<string, T>>(new Map())
  const selected = computed(() => Array.from(selection.value.values()))
  function toggle(row: T) {
    const next = new Map(selection.value)
    if (next.has(row.id)) next.delete(row.id)
    else next.set(row.id, row)
    selection.value = next
  }
  function togglePage(rows: T[]) {
    const next = new Map(selection.value)
    const remove = rows.every(item => next.has(item.id))
    for (const row of rows) {
      if (remove) next.delete(row.id)
      else next.set(row.id, row)
    }
    selection.value = next
  }
  function clear() {
    selection.value = new Map()
  }
  return { selection, selected, toggle, togglePage, clear }
}

export function useWindow<T>(batch = 40) {
  const page = ref(1)
  const total = ref(0)
  const source = shallowRef<T[]>([])
  const portion = computed(() => {
    const first = (page.value - 1) * batch
    return source.value.slice(first, first + batch)
  })
  const replace = (rows: T[]) => {
    source.value = rows
    total.value = rows.length
    page.value = 1
  }
  return { page, total, source, portion, batch, replace }
}
