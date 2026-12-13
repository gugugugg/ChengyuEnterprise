type PrintValues = (string | number | undefined | null)[]
type ReportSheet = {
  title: string
  meta?: string[]
  columns?: string[]
  rows?: PrintValues[]
  after?: string[]
  receipt?: string
  compact?: boolean
}

function paragraph(value: string, className?: string) {
  const tag = document.createElement('p')
  if (className) tag.className = className
  tag.textContent = value
  return tag
}

function makeSheet(spec: ReportSheet) {
  const article = document.createElement('article')
  article.className = spec.compact ? 'compact' : 'wide'
  const title = document.createElement('h1')
  title.textContent = spec.title
  article.append(title)
  for (const note of spec.meta || []) article.append(paragraph(note, 'meta'))
  if (spec.receipt) {
    const pre = document.createElement('pre')
    pre.textContent = spec.receipt
    article.append(pre)
  }
  if (spec.columns) {
    const table = document.createElement('table')
    const head = table.createTHead()
    const tr = head.insertRow()
    for (const label of spec.columns) {
      const cell = document.createElement('th')
      cell.textContent = label
      tr.append(cell)
    }
    const body = table.createTBody()
    for (const values of spec.rows || []) {
      const row = body.insertRow()
      for (const value of values) row.insertCell().textContent = String(value ?? '')
    }
    article.append(table)
  }
  for (const end of spec.after || []) article.append(paragraph(end, 'mark'))
  return article
}

/** 打印独立单据，避免把同屏的收银明细、操作按钮和其他窗口带到签收联。 */
export function printSheets(...sheets: ReportSheet[]) {
  const frame = document.createElement('iframe')
  frame.className = 'print-frame'
  frame.title = '打印单据'
  document.body.append(frame)
  const paper = frame.contentDocument!
  paper.title = sheets[0]?.title || '单据'
  const style = paper.createElement('style')
  style.textContent = [
    'body { font: 12px/1.55 "Microsoft YaHei", sans-serif; color:#000 }',
    'article:not(:last-child) { break-after: page }',
    'h1 { font-size:18px; text-align:center; margin: 8px 0 14px }',
    'p { margin: 4px 0 }',
    'table { margin:12px 0; border-collapse:collapse; width:100%; font-variant-numeric:tabular-nums }',
    'td,th { border:1px solid #888; padding:5px 8px; text-align:left }',
    'tr { break-inside:avoid }',
    '.mark { margin-top:12px }',
    '.compact { width:70mm; margin:auto }',
    '.compact td,.compact th { border:none; border-bottom:1px dashed #666; padding:4px 0 }',
    'pre { white-space:pre-wrap; padding:0; margin:8px 0 }',
  ].join('')
  paper.head.append(style)
  for (const sheet of sheets) paper.body.append(makeSheet(sheet))
  frame.contentWindow!.onafterprint = () => frame.remove()
  frame.contentWindow!.print()
}
