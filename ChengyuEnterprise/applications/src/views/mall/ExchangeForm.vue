<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { desks, upload, type Arrival, type Contents, type Scan, type Volume } from '@/core/concourse'
import { separate } from '@/core/register'
import { type Lease, equipment } from '@/core/mall'
import { useList } from '@/core/lists'
import { shop, today, currency } from '@/core/station'
import { current, issue } from '@/core/district'
import { money } from '@/core/format'
import { useAction, notify } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'

const props=defineProps<{action:string;initial:string}>()
const emit=defineEmits<{close:[];done:[tab:string,key:string]}>()
const titles:Record<string,string>={receive:'接收文件',compose:'合卷',alias:'柜号对照'}
const alias=props.action==='alias'
const compose=props.action==='compose'
const machine=ref(props.initial||(alias?'*':''))
const reference=ref('')
const file=ref<File>()
const data=ref('')
const date=ref(today.value)
const end=ref('')
const memo=ref('')
const lease=ref('')
const numbers=ref('')
const scan=ref<Scan>()
const contents=ref<Contents>()
const {working,reason,perform}=useAction()
const options=useList<Lease>('mall/leases',current(),{enabled:alias,size:100})
const ready=computed(()=>alias||compose||!!scan.value||!!contents.value)
watch(machine,()=>{scan.value=undefined})
function choose(e:Event) {
  file.value=(e.target as HTMLInputElement).files?.[0]
  scan.value=undefined
  contents.value=undefined
  data.value=''
  const name=file.value?.name
  if(name&&!reference.value)reference.value=name.replace(/\.[^.]+$/,'')
}
function preview() {
  perform(async()=>{
    if(!file.value)return
    data.value=await upload(file.value)
    if(file.value.name.toLowerCase().endsWith('.dpb')){
      contents.value=await issue<Contents>('mall/packages/read',{content:data.value})
      machine.value=contents.value.machine
      reference.value=contents.value.reference
    }else{
      scan.value=await issue<Scan>('mall/arrivals/preview',{machine:machine.value||'DP',content:data.value})
    }
  },true)
}
function submit(){
  if(!ready.value)return preview()
  perform(async()=>{
    if(alias){
      await issue('mall/aliases',{
        lease:lease.value,printed:reference.value,terminal:machine.value,starts:date.value,
        ends:end.value||undefined,memo:memo.value,
      })
      notify('柜号对照已登记',machine.value+' · '+reference.value)
      emit('done','aliases','')
    }else if(compose||contents.value){
      const batch=compose?await issue<Volume>('mall/packages',{
        machine:machine.value,reference:reference.value,date:date.value,folios:separate(numbers.value),memo:memo.value,
      }):await issue<Volume>('mall/packages/receive',{content:data.value,memo:memo.value})
      notify(compose?'合卷完成':'卷册已接收',batch.reference+' · '+batch.sheets+' 份')
      emit('done','packages',batch.id)
    }else{
      const incoming=await issue<Arrival>('mall/arrivals',{
        machine:machine.value,reference:reference.value,content:data.value,name:file.value?.name,
      })
      notify(incoming.repeat?'已收过此件':'日报已收件',incoming.machine+' · '+incoming.reference)
      emit('done','arrivals',incoming.id)
    }
  },true)
}
</script>

<template>
  <Modal :title="titles[action]" :subtitle="shop.name" size="lg" :submit="ready?'确认登记':'预览文件'"
    :pending="working" :error="reason||options.error.value" @close="emit('close')" @submit="submit">
    <div class="stack">
      <label class="field" v-if="!alias&&!compose"><span>单份日报或卷册</span>
        <input type="file" accept=".dps,.dpb,.txt" @change="choose" :disabled="working" required>
      </label>
      <div class="form-grid">
        <label class="field"><span>营业机号</span><input v-model.trim="machine" :readonly="!!contents" :required="ready" placeholder="单份日报在此指定"></label>
        <label class="field"><span>{{alias?'打印柜号':'交接单号'}}</span><input v-model.trim="reference" :readonly="!!contents" :required="ready"></label>
        <label v-if="alias||compose" class="field"><span>{{alias?'启用日':'营业日'}}</span><input type="date" v-model="date" required></label>
        <label v-if="alias" class="field"><span>截止日</span><input type="date" v-model="end"></label>
      </div>
      <template v-if="alias">
        <label class="field"><span>对应经营柜</span><select v-model="lease" required>
          <option value="">选择柜组</option>
          <option v-for="r in options.items.value" :key="r.id" :value="r.id">{{r.trade_name}} · {{r.external_code}} · {{r.id}}</option>
        </select></label>
        <p class="gloss">通用对照的机号填 * 。同名柜组另按机号登记专用对照。</p>
      </template>
      <label class="field" v-if="compose"><span>日报号</span>
        <textarea v-model="numbers" rows="4" required placeholder="按装卷顺序输入，多个日报用逗号或换行分隔"></textarea>
      </label>
      <template v-if="scan">
        <h3>{{scan.source.store}} · {{scan.source.business_day}} · {{equipment[scan.source.edition]}}</h3>
        <div class="surface grid-wrap"><table class="grid-table small">
          <thead><tr><th>打印柜号</th><th>经营柜</th><th>核对</th><th class="num">营业净额</th><th class="num">实付</th></tr></thead>
          <tbody><tr v-for="r in scan.items" :key="r.line">
            <td>{{r.origin.code}}</td><td>{{r.lease||'待认领'}}</td><td><StateTag :terms="desks" :value="r.state"/></td>
            <td class="num">{{money(r.origin.net,currency)}}</td><td class="num">{{money(r.origin.payable,currency)}}</td>
          </tr></tbody>
        </table></div>
      </template>
      <template v-if="contents">
        <h3>{{contents.day}}　共 {{contents.documents.length}} 件 · {{contents.records}} 行</h3>
        <div class="surface grid-wrap"><table class="grid-table small">
          <thead><tr><th>原号</th><th>版次</th><th>营业日</th><th>机型</th><th>字节</th><th class="num">净额</th></tr></thead>
          <tbody><tr v-for="d in contents.documents" :key="d.sequence">
            <td>{{d.ref}}</td><td>{{d.revision}}</td><td>{{d.business_day}}</td><td>{{equipment[d.edition]}}</td>
            <td>{{d.bytes}}</td><td class="num">{{money(d.totals?.net,currency)}}</td>
          </tr></tbody>
        </table></div>
      </template>
      <label v-if="alias||compose||contents" class="field"><span>备注</span><input v-model.trim="memo"></label>
    </div>
  </Modal>
</template>
