export type Currency = 'CNY' | 'JPY' | 'USD'
export const units: Record<Currency, string> = { CNY: '人民币', JPY: '日元', USD: '美元' }
export const symbols: Record<Currency, string> = { CNY: '¥', JPY: '¥', USD: '$' }
export const regions: Record<string, string> = { CN: '中国', JP: '日本', US: '美国' }

export function places(unit: Currency) {
  return unit === 'JPY' ? 0 : 2
}

export function toMinor(value: number | string, unit: Currency) {
  return Math.round(Number(value) * 10 ** places(unit))
}

export function fromMinor(n: number, unit: Currency) {
  return (n / 10 ** places(unit)).toFixed(places(unit))
}

export function amountStep(unit: Currency) {
  return unit === 'JPY' ? 1 : 0.01
}

const numberFormat = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 3 })
const yuan = new Intl.NumberFormat('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

export function numeric(value: number | undefined | null) {
  return value == null ? '—' : numberFormat.format(value)
}

export function money(n: number | null | undefined, unit: Currency = 'CNY', withUnit = false) {
  if (n == null) return '—'
  const unsigned = unit === 'JPY' ? numberFormat.format(Math.abs(n)) : yuan.format(Math.abs(n) / 100)
  return (n < 0 ? '−' : '') + (withUnit ? symbols[unit] : '') + unsigned
}

export function signedMoney(n: number, unit: Currency) {
  return (n > 0 ? '+' : '') + money(n, unit)
}

export function qty(milli: number | undefined | null) {
  return milli == null ? '—' : numeric(milli / 1000)
}

export function quantityInput(milli: number) {
  return String(milli / 1000)
}

export function milli(display: number | string) {
  return Math.round(Number(display) * 1000)
}

export function quantitySign(milli: number) {
  return (milli > 0 ? '+' : '') + qty(milli)
}

export function percent(bp: number | null) {
  return bp == null ? '—' : numeric(bp / 100) + '%'
}

export function ratio(value: number, max: number) {
  return max ? Math.round(1000 * value / max) / 10 : 0
}

export function shortDate(value?: string | null) {
  return value ? value.slice(0, 10) : '—'
}

export function chineseDay(value: string) {
  const [year, month, day] = value.slice(0,10).split('-')
  return year + '年' + Number(month) + '月' + Number(day) + '日'
}

export function timeOf(value?: string | null, seconds = false) {
  return value ? value.slice(11, seconds ? 19 : 16) : '—'
}

export function stamp(value?: string | null) {
  return value ? value.slice(0, 16).replace('T', ' ') : '—'
}

export function shiftDays(iso: string, offset: number) {
  const d = new Date(iso.slice(0,10) + 'T00:00:00Z')
  d.setUTCDate(d.getUTCDate() + offset)
  return d.toISOString().slice(0, 10)
}

export function previousMonth(iso: string) {
  return shiftDays(iso.slice(0,7) + '-01', -1).slice(0, 7)
}

export function daysBetween(a: string, b: string) {
  return Math.round((Date.parse(b.slice(0,10)) - Date.parse(a.slice(0,10))) / 86400000)
}

export function weekStart(iso: string) {
  const day = new Date(iso.slice(0, 10) + 'T00:00:00Z').getUTCDay()
  return shiftDays(iso, 1 - (day || 7))
}

export function regionalTime(value: string, zone: string) {
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: zone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).format(new Date(value)).replaceAll('/', '-')
}

export function dayLabel(iso: string) {
  const d = new Date(iso.slice(0, 10) + 'T00:00:00Z')
  return ['周日','周一','周二','周三','周四','周五','周六'][d.getUTCDay()]
}

export function compact(n: number | null | undefined) {
  if (n == null) return '—'
  const absolute = Math.abs(n)
  if (absolute >= 100000000) return numeric(Math.round(n / 1000000) / 100) + '亿'
  if (absolute >= 10000) return numeric(Math.round(n / 100) / 100) + '万'
  return numeric(n)
}

export function joinText(values: (string | number | null | undefined)[], separator = ' · ') {
  return values.filter(value => value !== undefined && value !== null && value !== '').join(separator)
}

export function elapsed(start?: string | null, end?: string | null) {
  if (!start || !end) return '—'
  const ms = Math.max(0, Date.parse(end) - Date.parse(start))
  if (ms < 1000) return numeric(ms) + ' 毫秒'
  if (ms < 60000) return numeric(Math.round(ms / 100) / 10) + ' 秒'
  if (ms < 3600000) return Math.floor(ms / 60000) + ' 分 ' + Math.floor(ms / 1000) % 60 + ' 秒'
  return Math.floor(ms / 3600000) + ' 小时 ' + Math.floor(ms / 60000) % 60 + ' 分'
}
