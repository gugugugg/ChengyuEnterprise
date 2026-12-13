import { useRoute, useRouter } from 'vue-router'

/** 地址栏只保留能跨工作站传递的查询条件。 */
export function useJump() {
  const route = useRoute()
  const router = useRouter()
  function read(field: string, fallback = '') {
    const value = route.query[field]
    return typeof value === 'string' ? value : fallback
  }
  function consume(...keys: string[]) {
    const query = {...route.query}
    for (const key of keys) delete query[key]
    router.replace({query})
  }
  function move(path: string, query: Record<string,string | number | undefined> = {}) {
    return router.push({path, query})
  }
  return {read, move, consume}
}
