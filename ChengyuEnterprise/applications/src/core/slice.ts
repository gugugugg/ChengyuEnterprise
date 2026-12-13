import { computed, ref, toValue, watch, type MaybeRefOrGetter } from 'vue'

export function useRows<T>(rows:MaybeRefOrGetter<T[]>, batch = 20) {
  const page = ref(1)
  const size = ref(batch)
  const count = computed(() => toValue(rows).length)
  const pages = computed(() => Math.max(1,Math.ceil(count.value/size.value)))
  const portion = computed(() => {
    const start = (page.value-1)*size.value
    return toValue(rows).slice(start,start+size.value)
  })
  watch(size, () => page.value=1)
  watch(count, () => {
    if (page.value > pages.value) page.value = pages.value
  })
  function locate(index:number) {
    page.value = Math.floor(index/size.value)+1
  }
  return {page,size,count,pages,portion,locate}
}

export function contains(keyword:string, ...fields: (string|number|null|undefined)[]) {
  if (!keyword) return true
  const value = keyword.toLocaleLowerCase().trim()
  return fields.some(field=>String(field??'').toLocaleLowerCase().includes(value))
}
