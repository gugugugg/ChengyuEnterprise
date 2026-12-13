import { notify } from './notices'

export async function copyText(text: string, label = '单号') {
  try {
    await navigator.clipboard.writeText(text)
    notify('已复制' + label, text)
  } catch {
    notify('无法自动复制，请选中内容复制', text, 'notice')
  }
}
