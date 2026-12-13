<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { RotateCcw, Save, ReceiptText } from 'lucide-vue-next'
import { currency,operator,shop,today,workstation,type StationSettings } from '@/core/station'
import { storeForm,storeQuery } from '@/core/catalog'
import { useRead } from '@/core/lists'
import { post } from '@/core/rpc'
import { units } from '@/core/format'
import { notify,useAction } from '@/core/notices'
import AsyncState from '@/shared/AsyncState.vue'

const {data,loading,error,refresh}=useRead<StationSettings>('settings',storeQuery)
const {perform,working}=useAction()
const draft=ref<StationSettings>()
const dirty=computed(()=>JSON.stringify(draft.value)!==JSON.stringify(data.value))
const title=workstation.role==='hq'?'经营设置':'柜台设置'
function reset() {
  if (data.value) draft.value={...data.value}
}
watch(data,reset)
function save() {
  perform(async()=>{
    const saved=await post<StationSettings>('settings',{...draft.value,...storeForm()})
    data.value=saved
    notify('柜台设置已更新',shop.value.name)
  })
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>{{ title }}</h1><p>{{ shop.name }}　·　{{ shop.id }}　·　{{ units[currency] }}</p></div>
      <div class="actions">
        <button class="btn" :disabled="!dirty||working" @click="reset"><RotateCcw :size="16"/>撤销更改</button>
        <button class="btn-primary" type="submit" form="branch-settings" :disabled="!dirty||working"><Save :size="16"/>保存设置</button>
      </div>
    </header>
    <AsyncState :error="error" :loading="loading" @retry="refresh">
      <form v-if="draft" id="branch-settings" class="station-layout" @submit.prevent="save">
        <section class="surface station-form">
          <div class="stack">
            <h2>收据版式</h2>
            <div class="form-grid">
              <label class="field">票头名称<input v-model.trim="draft.receipt_title" required></label>
              <label class="field">服务电话<input v-model.trim="draft.receipt_phone" type="tel" placeholder="不在票面显示"></label>
              <label class="field span-all">票尾寄语<textarea v-model="draft.footer" rows="2" /></label>
              <label class="field">收据份数<input type="number" v-model.number="draft.receipt_copies" required min="1"></label>
              <label class="field">票面宽度
                <select v-model.number="draft.ticket_width"><option v-for="width in [32,42,48,56]" :key="width" :value="width">{{ width }} 列</option></select>
              </label>
            </div>
            <div class="row-wide wrap">
              <label class="field-inline"><input type="checkbox" v-model="draft.show_tax">打印税额</label>
              <label class="field-inline"><input type="checkbox" v-model="draft.show_operator">打印收银员</label>
              <label class="field-inline"><input type="checkbox" v-model="draft.auto_print">结账自动打印</label>
            </div>
          </div>
          <div class="stack">
            <h2>营业偏好</h2>
            <div class="form-grid">
              <label class="field">交班方式
                <select v-model="draft.handover_mode"><option value="operator">按收银员交接</option><option value="drawer">按钱箱交接</option></select>
              </label>
              <label class="field">同步提醒间隔（分钟）<input type="number" min="1" required v-model.number="draft.sync_interval"></label>
            </div>
            <div class="row-wide wrap">
              <label class="field-inline"><input type="checkbox" v-model="draft.open_drawer">现金收款后开钱箱</label>
              <label class="field-inline"><input type="checkbox" v-model="draft.low_stock">收银时提示库存不足</label>
            </div>
          </div>
          <div class="row-between wrap">
            <RouterLink class="btn-link" to="/pos/equipment">门店设备管理</RouterLink>
            <RouterLink class="btn-link" :to="'/'+workstation.role+'/sync'">查看同步记录</RouterLink>
          </div>
        </section>
        <aside class="surface preview stack">
          <h2 class="row-tight"><ReceiptText :size="18"/>收据预览</h2>
          <div class="paper" :style="{'max-width': (draft.ticket_width+4)+'ch'}">
            <strong>{{ draft.receipt_title }}</strong>
            <p>{{ today }}　{{ shop.id }}</p>
            <div class="lines"><p>品名　　　　　数量　　　金额</p><span>· · ·</span></div>
            <p class="row-between">实收<span>{{ currency }}</span></p>
            <p v-if="draft.show_operator">收银员　{{ operator }}</p>
            <p v-if="draft.show_tax">其中税额</p>
            <p v-if="draft.receipt_phone">服务台　{{ draft.receipt_phone }}</p>
            <p class="footer-text">{{ draft.footer }}</p>
          </div>
          <small class="subtle">实际换行以小票机的纸宽和编码为准</small>
        </aside>
      </form>
    </AsyncState>
  </main>
</template>

<style scoped>
.station-layout { display:grid; grid-template-columns:minmax(0,1.65fr) minmax(340px,1fr); gap:var(--gap); align-items:start }
.station-form>div,.preview { padding:var(--space) }
.station-form>div+div { border-top:1px solid var(--rule) }
.preview { align-items:center; background:#e5eced }
.preview h2 { align-self:flex-start }
.paper { width:100%; background:white; font:13px/1.8 var(--font-ref); padding:24px 2ch; box-shadow:0 8px 13px #35485512; overflow-wrap:anywhere }
.paper strong { display:block; font-size:18px; text-align:center; margin-bottom:12px }
.lines { border-block:1px dashed var(--muted); margin:12px 0; padding:8px 0; color:var(--quiet) }
.lines span { display:block; margin:24px auto; text-align:center }
.footer-text { margin-top:20px; white-space:pre-wrap; text-align:center }
@media(max-width:980px){.station-layout {grid-template-columns:1fr}}
</style>
