import { computed, reactive, ref } from 'vue'
import type { Currency } from './format'
import { get } from './rpc'
import { errorMessage } from './notices'

export type Role = 'pos' | 'warehouse' | 'hq'

export const roles: Record<Role, {name: string; title: string; hint: string; alias: string; start: string}> = {
  pos: {
    name: '门店收银',
    title: '门店收银',
    hint: '开班、销售、交接与售后',
    alias: '林舒',
    start: '/pos',
  },
  warehouse: {
    name: '仓库作业',
    title: '仓储中心',
    hint: '采购收货、调拨与盘点',
    alias: '钱玥',
    start: '/warehouse',
  },
  hq: {
    name: '集团总部',
    title: '经营中心',
    hint: '经营分析、商品、会员与财务',
    alias: '周蔚',
    start: '/hq',
  },
}

export interface Store {
  id: string
  name: string
  region: string
  currency: Currency
  zone: string
  warehouse_id: string
}

export interface Warehouse {
  id: string
  name: string
  region: string
  currency?: Currency
}

export interface Shift {
  id: string
  store_id: string
  operator: string
  opening: number
  status: 'open'|'closed'
  opened_at: string
  closed_at: string | null
  sales: number
  refunds: number
  tickets: number
  expected_cash: number
  actual_cash: number | null
  cash_in: number
  cash_out: number
  note?: string
}

export interface StationStatus {
  company: string
  version: string
  stores: Store[]
  warehouses: Warehouse[]
  store_id: string
  store: Store
  shift: Shift | null
  online: boolean
  business_date: string
  local_time: string
}

export interface StationSettings {
  store_id: string
  receipt_title: string
  footer: string
  auto_print: boolean
  show_tax: boolean
  low_stock: boolean
  language: string
  sync_interval: number
  receipt_copies: number
  ticket_width: number
  open_drawer: boolean
  handover_mode: string
  receipt_phone: string
  receipt_locale: string
  show_operator: boolean
  training: boolean
}

const recentRole = localStorage.getItem('cy.last-role')
const last: Role = recentRole === 'warehouse' || recentRole === 'hq' ? recentRole : 'pos'

export const workstation = reactive({
  role: last,
  selectedDepot: localStorage.getItem('cy.depot') || '',
  operators: {
    pos: localStorage.getItem('cy.operator.pos') || roles.pos.alias,
    warehouse: localStorage.getItem('cy.operator.warehouse') || roles.warehouse.alias,
    hq: localStorage.getItem('cy.operator.hq') || roles.hq.alias,
  },
})
export const status = ref<StationStatus>()
export const startupError = ref('')
export const operator = computed(() => workstation.operators[workstation.role])
export const shop = computed(() => status.value!.store)
export const stores = computed(() => status.value!.stores)
export const depots = computed(() => status.value!.warehouses)
export const shopId = computed(() => shop.value.id)
export const currency = computed(() => shop.value.currency)
export const today = computed(() => status.value!.business_date)
export const shift = computed(() => status.value?.shift)
export const online = computed(() => status.value?.online)
export const depot = computed(() => depots.value.find(x => x.id === workstation.selectedDepot) || depots.value[0])
export const depotId = computed(() => depot.value.id)
export const depotStore = computed(() => stores.value.find(x => x.warehouse_id === depotId.value) || shop.value)
export const depotCurrency = computed<Currency>(() => depot.value.currency || depotStore.value.currency)

export function storeName(id?: string) {
  if (!id) return '全部门店'
  return stores.value.find(x => x.id === id)?.name || id
}

export function storeCurrency(id?: string) {
  return stores.value.find(x => x.id === id)?.currency || currency.value
}

export function warehouseName(id?: string) {
  return depots.value.find(x => x.id === id)?.name || id || '—'
}

export function storeShort(store: Store) {
  return store.name.replace(/^澄屿(百货|超市|生活)?\s*[·・]?\s*/, '')
}

export function activate(role: Role, staff: string) {
  workstation.operators[role] = staff.trim()
  workstation.role = role
  localStorage.setItem('cy.operator.' + role, workstation.operators[role])
  localStorage.setItem('cy.last-role', role)
}

export function chooseDepot(key: string) {
  workstation.selectedDepot = key
  localStorage.setItem('cy.depot', key)
}

export async function chooseShop(id: string) {
  const view = await get<StationStatus>('status', {store_id: id})
  status.value = view
  localStorage.setItem('cy.store', view.store_id)
  sessionStorage.setItem('counter.location', view.store_id)
}

export async function refreshStatus() {
  const current = shopId.value
  const view = await get<StationStatus>('status', {store_id: current})
  if (current === shopId.value) status.value = view
}

export async function bootstrap() {
  startupError.value = ''
  const id = sessionStorage.getItem('counter.location') || localStorage.getItem('cy.store') || 'CN01'
  try {
    await chooseShop(id)
    if (!workstation.selectedDepot) chooseDepot(shop.value.warehouse_id)
  } catch (e) {
    startupError.value = errorMessage(e)
  }
}
