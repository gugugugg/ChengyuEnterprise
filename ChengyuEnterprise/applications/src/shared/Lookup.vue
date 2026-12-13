<script lang="ts" setup generic="T extends object">
import { computed, nextTick, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { Check, LoaderCircle, Search, X } from 'lucide-vue-next'
import { get, isCancelled, type Page, type Query } from '@/core/rpc'
import { errorMessage } from '@/core/notices'

const props = defineProps<{
  path: string
  filters?: Query
  placeholder: string
  name: (row: T) => string
  detail?: (row: T) => string
  right?: (row: T) => string
  rowKey?: keyof T
  resetOnSelect?: boolean
  autofocus?: boolean
  disabled?: boolean
}>()

const emit = defineEmits<{select: [row:T]; clear: []}>()
const selected = defineModel<T | undefined | null>()
const query = ref('')
const rows = shallowRef<T[]>([])
const total = ref(0)
const error = ref('')
const active = ref(false)
const loading = ref(false)
const highlighted = ref(0)
const anchor = ref<HTMLElement>()
const list = ref<HTMLElement>()
const input = ref<HTMLInputElement>()
let timer: number
let current: AbortController | undefined
const filters = computed(() => JSON.stringify(props.filters || {}))
const chosen = computed(() => selected.value ? props.name(selected.value) : '')

function close() {
  active.value = false
  current?.abort()
  window.clearTimeout(timer)
}

function reset() {
  selected.value = undefined
  query.value = ''
  emit('clear')
  focus()
}

function pick(item: T) {
  if (!props.resetOnSelect) selected.value = item
  query.value = ''
  emit('select', item)
  close()
}

async function load() {
  current?.abort()
  current = new AbortController()
  const signal = current.signal
  error.value = ''
  loading.value = true
  try {
    const response = await get<Page<T>>(props.path, {
      ...props.filters, q: query.value.trim(), limit: 15, page: 1
    }, signal)
    rows.value = response.items
    total.value = response.total
    highlighted.value = 0
    if (list.value) list.value.scrollTop = 0
  } catch (e) {
    if (!isCancelled(e)) error.value = errorMessage(e)
  } finally {
    if (!signal.aborted) loading.value = false
  }
}

function show() {
  if (props.disabled || active.value) return
  active.value = true
  load()
}

function focus() {
  nextTick(() => input.value?.focus())
}

function step(d: number) {
  show()
  const count = rows.value.length
  if (!count) return
  highlighted.value = (highlighted.value + count + d) % count
  const child = list.value?.children[highlighted.value]
  child?.scrollIntoView({block: 'nearest'})
}

async function commit(event: KeyboardEvent) {
  if (event.isComposing) return
  event.preventDefault()
  if (!active.value) return show()
  if (timer || loading.value) {
    window.clearTimeout(timer)
    await load()
    timer = 0
  }
  if (rows.value[highlighted.value]) pick(rows.value[highlighted.value])
}

function leave(event: FocusEvent) {
  const to = event.relatedTarget as Node | null
  if (!to || !anchor.value?.contains(to)) close()
}

function escape(event: KeyboardEvent) {
  if (active.value) {
    event.preventDefault()
    event.stopPropagation()
    close()
  }
}

watch([query, filters], () => {
  if (!active.value) return
  current?.abort()
  clearTimeout(timer)
  timer = window.setTimeout(() => {
    timer = 0
    load()
  }, 180)
})
onBeforeUnmount(close)
defineExpose({focus, reset})
</script>

<template>
  <div ref="anchor" class="lookup" @focusout="leave">
    <div v-if="selected && !active" class="chosen">
      <Check :size="16" class="accent" />
      <button type="button" class="grow truncate" :disabled="disabled" @click="reset">{{ chosen }}</button>
      <button v-if="!disabled" type="button" class="btn-icon small" aria-label="清除选择" @click="reset">
        <X :size="15" />
      </button>
    </div>
    <div v-else class="input">
      <Search :size="16" class="subtle" />
      <input
        ref="input"
        v-model="query"
        :autofocus="autofocus"
        :placeholder="placeholder"
        :aria-label="placeholder"
        :disabled="disabled"
        autocomplete="off"
        role="combobox"
        :aria-expanded="active"
        @focus="show"
        @input="show"
        @click="show"
        @keydown.up.prevent="step(-1)"
        @keydown.down.prevent="step(1)"
        @keydown.esc="escape"
        @keydown.enter="commit"
      >
      <LoaderCircle v-if="loading && active" class="busy subtle" :size="15" />
    </div>
    <div v-if="active" ref="list" class="options" role="listbox">
      <p v-if="error" class="negative">{{ error }}</p>
      <template v-else>
        <button
          v-for="(row, i) of rows"
          :key="rowKey ? String(row[rowKey]) : i"
          type="button"
          role="option"
          :aria-selected="i === highlighted"
          @pointerdown.prevent
          @click="pick(row)"
        >
          <span class="shrink">
            <span class="name">{{ name(row) }}</span>
            <span v-if="detail" class="aux">{{ detail(row) }}</span>
          </span>
          <span v-if="right" class="num">{{ right(row) }}</span>
        </button>
        <p v-if="!rows.length && !loading" class="subtle">未找到匹配项</p>
        <p v-else-if="total > rows.length" class="gloss">共 {{ total }} 项，可补充关键词缩小范围</p>
        <p v-else-if="loading && !rows.length" class="gloss">读取中…</p>
      </template>
    </div>
  </div>
</template>

<style scoped>
.lookup { position: relative; min-width: 0 }
.input, .chosen {
  display: flex;
  gap: 8px;
  align-items: center;
  padding-inline: 11px 7px;
  background: white;
  border: 1px solid var(--field);
  border-radius: var(--small);
  min-height: 38px;
}
.chosen { background: var(--mist) }
.chosen .grow { text-align: left }
.input:focus-within { border-color: var(--focus) }
.input input:is(:enabled,:disabled) {
  flex: 1;
  width: 0;
  padding: 0;
  min-height: 35px;
  outline: none;
  border: none;
  box-shadow: none;
}
.options {
  position: absolute;
  top: calc(100% + 5px);
  left: 0;
  right: 0;
  background-color: white;
  z-index: 6;
  max-height: min(290px,40vh);
  overflow-y: auto;
  overscroll-behavior: contain;
  box-shadow: 0 8px 24px rgb(23 56 78 / 15%);
  border: 1px solid var(--line);
  border-radius: 9px;
  padding: 4px;
}
.options button {
  display: flex;
  width: 100%;
  padding: 8px 10px;
  justify-content: space-between;
  gap: 8px;
  text-align: left;
}
.options button[aria-selected=true] { background: var(--mist); color: var(--port) }
.options button:hover { background: var(--hover) }
.options .name { font-weight: var(--medium) }
.options p { padding: 9px 10px }
</style>
