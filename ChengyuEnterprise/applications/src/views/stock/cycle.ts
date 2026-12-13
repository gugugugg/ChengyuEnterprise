import { qty, joinText, fromMinor } from '@/core/format'
import { type Glossary } from '@/core/labels'
import { saveSheet } from '@/core/export'
import { printSheets } from '@/core/paper'
import { depot, depotCurrency } from '@/core/station'
import { get, doc } from '@/core/rpc'
import type { Stock } from './stock'

export interface CycleScope {
  sku?: string
  bin?: string
  category?: string
  non_empty?: boolean
  since?: string
  changed_after?: string
  skus?: string[]
}

export interface CycleRow {
  id: string
  title: string
  operator: string
  kind: string
  bin: string
  scope: string
  status: string
  opened_at: string
  closed_at?: string
  signed_by?: string
  line_count: number
  completed: number
}

export interface CycleLine extends Pick<Stock,'sku'|'name'|'bin'|'unit'|'weighted'|'cost'|'category'|'barcode'> {
  book_milli: number
  current_milli: number
  actual_milli: number | null
  recount_milli: number | null
  result_milli: number | null
  discrepancy_milli: number | null
  difference_value: number | null
  first_by?: string
  second_by?: string
  updated_at?: string
  memo?: string
}

export interface Count {
  sku: string
  count_milli: number
  memo: string
}

export interface Cycle extends Omit<CycleRow,'scope'|'line_count'|'completed'> {
  scope: CycleScope
  lines: CycleLine[]
  summary: {
    count: number
    completed: number
    pending: number
    discrepancies: number
    over: number
    under: number
    variance: number
  }
}

export const cycleTypes: Record<string,string> = {
  routine:'常规盘点',
  blind:'盲盘',
  random:'抽盘',
  closing:'期末盘点',
}
export const cycleStates: Glossary = {
  counting:['初盘中','teal'],
  checking:['复盘中','purple'],
  closed:['已过账','green'],
  cancelled:['已取消',''],
}

export function scopeName(scope:CycleScope) {
  return joinText([
    scope.category, scope.bin, scope.skus?.length ? scope.skus.length+' 个指定商品' : '',
    scope.non_empty ? '非零库存' : '',
    scope.since ? scope.since+' 前未盘' : '',
    scope.changed_after ? scope.changed_after+' 起有变动' : '',
  ]) || '全仓'
}

export async function printCycle(form:Cycle) {
  const result = await get<{pages:{section:string;lines:CycleLine[]}[]}>(doc('cycles',form.id,'sheets'))
  const visible = form.kind !== 'blind'
  const counted = ['checking','closed'].includes(form.status)
  const sheets = result.pages.map(sheet=>({
    title:form.title+' · '+sheet.section,
    meta:[depot.value.name+'　'+form.id+'　'+cycleTypes[form.kind]],
    columns:['货位','货号','条码','品名','单位', ...(visible?['账面']:[]), ...(counted?['初盘']:[]),'实盘数','备注'],
    rows:sheet.lines.map(row=>[
      row.bin,row.sku,row.barcode,row.name,row.unit,...(visible?[qty(row.book_milli)]:[]),
      ...(counted?[qty(row.actual_milli)]:[]),'','',
    ]),
    after:['盘点人　　　　　　　　　复核人　　　　　　　　　日期'],
  }))
  printSheets(...sheets)
}

export function exportCycle(form:Cycle, rows:CycleLine[]) {
  const blind = form.status==='counting' && form.kind==='blind'
  saveSheet('盘点_'+form.id, [
    '货位','货号','条码','品名','单位','初盘','初盘人','复盘','复盘人',
    ...(blind?[]:['底表数','盘差','差异金额']),'备注',
  ], rows.map(r=>[
    r.bin,r.sku,r.barcode,r.name,r.unit,r.actual_milli==null?'':r.actual_milli/1000,r.first_by,
    r.recount_milli==null?'':r.recount_milli/1000,r.second_by,
    ...(blind?[]:[
      r.book_milli/1000, r.discrepancy_milli==null?'':r.discrepancy_milli/1000,
      r.difference_value==null?'':fromMinor(r.difference_value,depotCurrency.value),
    ]),r.memo,
  ]))
}
