<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { CalendarRange, CheckCheck, RotateCcw } from 'lucide-vue-next'
import { storeShort, shop, today } from '@/core/station'
import { books, current, issue, type Handoff, type Run } from '@/core/district'
import { sheets, type Catalogue, type Policy, type Review } from '@/core/proof'
import { useAction } from '@/core/notices'
import { useList, useRead } from '@/core/lists'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'

const props=defineProps<{ run?:string; base?:Review }>()
const emit=defineEmits<{close:[]; created:[record:Review]}>()
const selected=ref(props.base?.run_id||props.run||'')
const original=ref(props.base?.id||'')
const {perform,working,reason}=useAction()
const registry=useList<Run>('handoffs',current(),{size:100})
const source=useRead<Handoff>(()=>selected.value?'handoffs/'+selected.value:'',current())
const {data:catalogue,error,loading,refresh}=useRead<Catalogue>('balance/catalogue',current())
const policies=useList<Policy>('balance-policies',current({state:'active'}),{size:100})
const profile=ref(props.base?.profile||'morning')
const heading=ref(props.base?props.base.heading.replace(/ · 复核$/,'')+' · 复核':storeShort(shop.value)+'营业会核')
const from=ref(props.base?.first_day||'')
const through=ref(props.base?.last_day||today.value)
const selection=ref<string[]>(props.base?.sheets.map(s=>s.kind)||[])
const policy=ref('')
const retain=ref(false)
const strict=ref(false)
const note=ref('')
const groups=computed(()=>{
  const available=source.data.value?.books.map(x=>x.book)||[]
  return books.filter(x=>available.includes(x.code)).map(book=>({
    ...book,
    entries:(catalogue.value?.items||[]).filter(r=>r.area===book.code && (r.code!=='revenue'||available.includes('sales'))),
  }))
})
watch(registry.items,rows=>{
  if (!selected.value) selected.value=rows.find(r=>r.state!=='draft')?.id||''
})
watch(source.data,run=>{
  if (run && !props.base) from.value=run.first_day
})
function switchSet(id:string) {
  profile.value=id
  const included=catalogue.value?.profiles[id]||[]
  selection.value=groups.value.flatMap(group=>group.entries.filter(row=>included.includes(row.code)).map(row=>row.code))
}
watch(groups,groups=>{
  if (groups.length && !props.base) switchSet(profile.value)
})
function all() {
  if (props.base) selection.value=props.base.sheets.map(s=>s.kind)
  else switchSet(profile.value)
}
function produce() {
  perform(async()=>{
    const route=original.value?'balance/'+original.value+'/repeat':'handoffs/'+selected.value+'/balance'
    const record=await issue<Review>(route,{
      profile:profile.value,from:from.value,to:through.value,heading:heading.value,notes:note.value,
      tables:selection.value,policy:policy.value||undefined,retain:retain.value,
      tolerance:strict.value ? {}:undefined,
    })
    emit('created',record)
  },true)
}
</script>

<template>
  <Modal :title="base?'复核营业账':'编制会核底稿'" :subtitle="original||shop.name" size="lg"
    :submit="working?'正在核对…':'开始核对'" :disabled="!selection.length||!selected" :error="reason"
    :pending="working" @close="emit('close')" @submit="produce">
    <div class="stack">
      <div class="form-grid">
        <label class="field">
          <span>营业交接</span>
          <select v-model="selected" required :disabled="!!base">
            <option value="" disabled>选择已开账的交接期</option>
            <option v-for="r of registry.items.value.filter(s=>s.state!=='draft')" :key="r.id" :value="r.id">
              {{r.label}} · {{r.id}}
            </option>
          </select>
        </label>
        <label class="field"><span>底稿标题</span><input required v-model.trim="heading"></label>
        <label class="field"><span>追溯首日</span><input type="date" v-model="from" :min="source.data.value?.first_day" required></label>
        <label class="field"><span>核对至</span><input type="date" v-model="through" :min="from" required></label>
      </div>
      <AsyncState :loading="loading||source.loading.value" :error="error||source.error.value" @retry="refresh">
        <div class="row-between wrap">
          <strong class="row-tight"><CalendarRange :size="16" /> 会核目录</strong>
          <button type="button" class="btn-link" @click="all"><RotateCcw :size="14"/>还原选择</button>
        </div>
        <div class="office-submenu">
          <div class="segments">
            <button v-for="(name,k) in sheets" type="button" :key="k" :aria-pressed="profile===k"
              @click="switchSet(k)">{{name}}</button>
          </div>
        </div>
        <div class="surface">
          <div v-for="book in groups" :key="book.code" class="sheet-set">
            <div class="row-tight"><component :is="book.icon" class="accent" :size="17" /><strong>{{book.name}}</strong></div>
            <div class="options">
              <label v-for="item in book.entries" :key="item.code" class="option">
                <input type="checkbox" v-model="selection" :value="item.code">{{item.title}}
              </label>
            </div>
          </div>
          <div v-if="!groups.length" class="pad">先选营业交接，再指定分表。</div>
        </div>
      </AsyncState>
      <div class="form-grid">
        <label class="field">
          <span>尾差口径</span>
          <select v-model="policy">
            <option value="">{{base?'承接上次口径':'逐项严格核对'}}</option>
            <option v-for="item in policies.items.value" :key="item.id" :value="item.id">{{item.title}}</option>
          </select>
        </label>
        <label class="field"><span>说明</span><input v-model.trim="note" placeholder="附在会核册末页"></label>
      </div>
      <div class="option-group">
        <label class="option"><input type="checkbox" v-model="retain">保留相符行以备抽查</label>
        <label v-if="base&&!policy" class="option"><input type="checkbox" v-model="strict">本次改为逐项严格比较</label>
      </div>
    </div>
    <template #leading><span class="row-tight accent"><CheckCheck :size="16" />{{selection.length}} 张分表</span></template>
  </Modal>
</template>

<style scoped>
.sheet-set {
  display: grid;
  grid-template-columns: 116px minmax(0,1fr);
  padding: 13px 18px;
  align-items: baseline;
  gap: 10px;
}
.sheet-set + .sheet-set { border-top: 1px solid var(--rule) }
.options { display: grid; column-gap: 14px; grid-template-columns: repeat(auto-fill,minmax(106px,1fr)) }
@media(max-width:560px) { .sheet-set { grid-template-columns: minmax(0,1fr) } }
</style>
