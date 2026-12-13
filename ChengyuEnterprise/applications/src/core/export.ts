import { ref } from 'vue'
import { readPages, type Query, type Scalar } from './rpc'
import { notify, showError } from './notices'

export type CsvValue = Scalar
export type ColumnSpec<T> = [string, (row: T) => CsvValue]

function cell(v: CsvValue) {
  if (v == null) return ''
  const value = typeof v === 'string' && /^[=@+\-]/.test(v) && !/^-?\d+(?:\.\d+)?$/.test(v)
    ? "'" + v
    : String(v)
  return '"' + value.replaceAll('"', '""') + '"'
}

function csv(lines: CsvValue[][]) {
  return lines.map(row => row.map(cell).join(',') + '\r\n').join('')
}

export function saveBlob(filename: string, blob: Blob) {
  const link = document.createElement('a')
  const url = URL.createObjectURL(blob)
  link.href = url
  link.download = filename
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 5000)
}

export function saveSheet(name: string, headings: string[], data: CsvValue[][]) {
  const content = new Blob(['\ufeff', csv([headings]), csv(data)], {type: 'text/csv;charset=utf-8'})
  saveBlob(name + '.csv', content)
}

export function saveRows<T>(name: string, cols: ColumnSpec<T>[], data: T[]) {
  saveSheet(name, cols.map(c => c[0]), data.map(r => cols.map(c => c[1](r))))
}

export function usePagedExport<T>() {
  const running = ref(false)
  const count = ref(0)
  let current: AbortController | undefined
  async function exportAll(path: string, params: Query, name: string, cols: ColumnSpec<T>[]) {
    if (current) return
    const chunks: BlobPart[] = ['\ufeff', csv([cols.map(c => c[0])])]
    count.value = 0
    running.value = true
    current = new AbortController()
    try {
      for await (const page of readPages<T>(path, params, current.signal)) {
        chunks.push(csv(page.items.map(item => cols.map(c => c[1](item)))))
        count.value += page.items.length
      }
      saveBlob(name + '.csv', new Blob(chunks, {type:'text/csv;charset=utf-8'}))
      notify('已导出 ' + count.value + ' 条记录')
    } catch (e) {
      showError(e)
    } finally {
      current = undefined
      running.value = false
    }
  }
  function cancel() {
    current?.abort()
  }
  return {running, count, exportAll, cancel}
}
