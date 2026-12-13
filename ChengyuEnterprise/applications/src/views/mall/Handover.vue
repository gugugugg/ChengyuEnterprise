<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { current, issue } from '@/core/district'
import { handovers, progress, type Handover } from '@/core/mall'
import { amountStep, money, fromMinor, toMinor } from '@/core/format'
import { currency } from '@/core/station'
import { useRead } from '@/core/lists'
import { notify, useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import OfficeNote from '@/shared/OfficeNote.vue'

const props=defineProps<{id:string;title:string}>()
const emit=defineEmits<{changed:[];close:[]}>()
const path='mall/handovers/'+props.id
const {data:doc,error,loading,refresh}=useRead<Handover>(path,current())
const {working,reason,perform}=useAction()
const fields=ref<{id:string;actual:string|number;damage:string|number;accept:boolean;memo:string}[]>([])
const operator=ref('')
const cancel=ref(false)
const active=computed(()=>doc.value?.status==='checking')
const dirty=ref(false)
watch(doc,value=>{
  fields.value=(value?.items||[]).map(r=>({
    id:r.id,actual:r.actual??'',damage:fromMinor(r.damage||0,currency.value),memo:r.notes||'',accept:r.state==='settled',
  }))
  dirty.value=false
})
function asListed(){
  doc.value?.items.forEach((r,i)=>{
    if(r.kind!=='meter'&&fields.value[i].actual==='')fields.value[i].actual=r.agreed??''
  })
  dirty.value=true
}
function submit(){
  perform(async()=>{
    const items=fields.value.filter(r=>r.actual!=='').map(r=>({
      id:r.id,actual:Number(r.actual),damage:toMinor(r.damage,currency.value),accept:r.accept,memo:r.memo,
    }))
    const changed=await issue<Handover>(path+'/inspect',{items})
    doc.value=changed
    notify('点验记录已保存','尚待核实 '+changed.todo+' 项')
    emit('changed')
  },true)
}
function complete(memo?:string){
  perform(async()=>{
    if(cancel.value)await issue(path+'/cancel',{memo})
    else await issue(path+'/complete',{received:operator.value})
    notify(cancel.value?'已撤回点交':'交接完成',props.title)
    cancel.value=false
    emit('changed')
    await refresh()
  },true)
}
</script>

<template>
  <Modal :title="title+' · '+(handovers[doc?.kind||'']||'点交')" :subtitle="id" size="xl"
    :pending="working" :error="cancel?'':reason" @close="emit('close')">
    <AsyncState :error="error" :loading="loading&&!doc" @retry="refresh">
      <div class="stack" v-if="doc">
        <div class="row-between wrap">
          <div class="row-tight">
            <StateTag :value="doc.status" :terms="progress"/>
            <span>{{doc.effective}}　{{doc.operator}}　损坏金额 {{money(doc.damage,currency,true)}}</span>
          </div>
          <button class="btn" v-if="active" @click="asListed">按清单填未点实物</button>
        </div>
        <form class="stack" @submit.prevent="submit" @input="dirty=true">
          <div class="grid-wrap surface">
            <table class="grid-table small">
              <thead><tr><th>项目</th><th class="num">应交</th><th>实点 / 读数</th><th>损坏金额</th>
                <th>复核</th><th>状态</th><th>说明</th></tr></thead>
              <tbody>
                <tr v-for="(r,i) in doc.items" :key="r.id">
                  <td>{{r.name}}<p class="subtle">{{r.unit}}</p></td><td class="num">{{r.agreed??'—'}}</td>
                  <template v-if="active">
                    <td><input class="read" type="number" :aria-label="r.name+'实点'" v-model="fields[i].actual"></td>
                    <td><input class="read" type="number" :aria-label="r.name+'损坏金额'" v-model="fields[i].damage" :step="amountStep(currency)"></td>
                    <td><label class="row-tight"><input type="checkbox" v-model="fields[i].accept">协商一致</label></td>
                  </template>
                  <template v-else>
                    <td>{{r.actual??'—'}}</td><td>{{money(r.damage,currency)}}</td><td>{{r.state==='settled'?'协商一致':'—'}}</td>
                  </template>
                  <td><StateTag :value="r.state" :terms="progress"/></td>
                  <td><input v-if="active" :aria-label="r.name+'说明'" v-model="fields[i].memo"><span v-else>{{r.notes||'—'}}</span></td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="row-between" v-if="active">
            <span class="gloss">实物逐项清点，水电表另填表数。尚待核实 {{doc.todo}} 项。</span>
            <button class="btn" :disabled="working" type="submit">保存点验</button>
          </div>
        </form>
        <label v-if="active" class="field"><span>接收人</span><input v-model.trim="operator"></label>
        <p v-else class="gloss">接收人 {{doc.received||'—'}}　{{doc.notes}}</p>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="active">
        <button class="btn-link" @click="cancel=true">撤回点交</button>
        <span class="grow"></span>
        <button class="btn-primary" :disabled="working||!operator||dirty||!!doc?.todo" @click="complete()">接收签回</button>
      </template>
    </template>
  </Modal>
  <OfficeNote v-if="cancel" title="撤回点交" :subtitle="title" :error="reason" :pending="working" danger
    @save="complete" @close="cancel=false;reason=''"/>
</template>

<style scoped>
.read{width:110px;text-align:right}
</style>
