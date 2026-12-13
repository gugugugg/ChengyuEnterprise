<script setup lang="ts">
import { computed, ref } from 'vue'
import { CheckCheck, ClipboardList } from 'lucide-vue-next'
import { current, issue } from '@/core/district'
import { online } from '@/core/station'
import { sections, type Check, type Film, type Variance } from '@/core/film'
import { useList, useRead } from '@/core/lists'
import { notify, useAction } from '@/core/notices'
import { numeric, stamp } from '@/core/format'
import RecordSet from '@/shared/RecordSet.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'

interface Evolution {
  items:{state:string;before?:Variance;now?:Variance}[]
  totals:Record<string,number>
}
const props=defineProps<{volume:Film}>()
const emit=defineEmits<{refresh:[];show:[serial:number]}>()
const key=ref(props.volume.assessments[0]?.id||'')
const prior=ref('')
const comparables=computed(()=>props.volume.assessments.filter(r=>r.id!==key.value))
const category=ref('')
const selected=ref(['frame','catalog','net','print'])
const creating=ref(!key.value)
const note=ref('')
const {working,reason,perform}=useAction()
const path=computed(()=>'film-inspections/'+key.value)
const {data:sheet,loading,error,refresh}=useRead<Check>(path,current(),()=>!!key.value)
const changes=useRead<Evolution>(()=>path.value+'/repeat',current(()=>({with:prior.value})),()=>!!prior.value)
const results=useList<Variance>(()=>path.value+'/items',current(()=>({category:category.value})),
  {enabled:()=>!!key.value&&!prior.value})
const progress:Record<string,string>={pending:'仍有差异',changed:'有变化',closed:'已消除',new:'本次新增'}
const differences:Record<string,string>={
  net:'净额',amount:'金额',caption:'题签',tax:'税额',status:'状态',leaf:'底片页',
  box:'资料柜',box_slot:'柜格',qty_milli:'数量',clock:'时刻',hold_until:'保管期',
}
function choose(id:string) {
  key.value=id
  prior.value=category.value=''
  creating.value=false
}
function submit() {
  perform(async()=>{
    const check=await issue<Check>('films/'+props.volume.id+'/inspect',{
      sections:selected.value,remarks:note.value,
    })
    notify('复阅已登记','核对 '+numeric(check.rows)+' 项，差异 '+numeric(check.differences)+' 项')
    choose(check.id)
    note.value=''
    emit('refresh')
  },true)
}
</script>

<template>
  <div class="stack">
    <div class="row-between wrap">
      <select v-if="volume.assessments.length" :value="key" aria-label="复阅批次" @change="choose(($event.target as HTMLSelectElement).value)">
        <option v-for="r in volume.assessments" :key="r.id" :value="r.id">{{stamp(r.observed)}} · {{r.clerk}} / {{r.differences}} 项差异</option>
      </select>
      <span class="gloss" v-else>本卷还未复阅</span>
      <button class="btn-primary" @click="creating=true"><CheckCheck :size="15"/>新复阅</button>
    </div>
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <template v-if="sheet">
        <div class="surface">
          <div class="section-heading">
            <h3 class="row-tight"><ClipboardList :size="17"/>{{sheet.id}}</h3>
            <span>共 {{numeric(sheet.rows)}} 项　有差 {{numeric(sheet.differences)}} 项</span>
          </div>
          <div v-for="group in sheet.summary.groups" :key="group.category" class="body-line">
            <strong>{{group.title}}</strong>
            <span class="gloss">{{numeric(group.checked)}} 项</span>
            <button v-if="group.differences" class="btn-link" @click="prior='';category=group.category">{{numeric(group.differences)}} 项待查</button>
            <span v-else class="success">相符</span>
          </div>
          <footer class="paper-control" v-if="sheet.remarks">{{sheet.remarks}}</footer>
        </div>
        <div class="surface" v-if="sheet.differences||comparables.length">
          <div class="tools">
            <select v-model="prior" aria-label="对照批次">
              <option value="">本次明细</option>
              <option v-for="a in comparables" :key="a.id" :value="a.id">与 {{a.id}} 比较</option>
            </select>
            <select v-if="!prior" v-model="category" aria-label="复阅项目">
              <option value="">全部项目</option>
              <option v-for="c in sheet.sections" :key="c" :value="c">{{sections[c]}}</option>
            </select>
          </div>
          <AsyncState v-if="prior" :loading="changes.loading.value" :error="changes.error.value"
            :empty="!changes.data.value?.items.length" label="两次共同的复阅项目没有差异" @retry="changes.refresh">
            <div class="paper-control"><span v-for="(n,k) in changes.data.value?.totals" :key="k">{{progress[k]}} {{n}}</span></div>
            <div class="grid-wrap">
              <table class="grid-table">
                <thead><tr><th>项目</th><th>业务号</th><th>上次</th><th>本次</th><th>复查</th></tr></thead>
                <tbody>
                  <tr v-for="(r,i) in changes.data.value?.items" :key="i">
                    <td>{{sections[r.now?.category||r.before?.category||'']}}</td>
                    <td class="mono">{{r.now?.reference||r.before?.reference}}</td>
                    <td>{{r.before?.actual||'—'}}</td><td>{{r.now?.actual||'—'}}</td><td>{{progress[r.state]}}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </AsyncState>
          <RecordSet v-else :source="results" compact label="本次复阅无差异">
            <template #default="{items}">
              <table class="grid-table">
                <thead><tr><th>项目</th><th>参照号</th><th>登记值</th><th>复阅值</th></tr></thead>
                <tbody>
                  <tr v-for="r in items" :key="r.position">
                    <td>{{sections[r.category]}}<span class="aux">{{differences[r.field]||r.field}}</span></td>
                    <td>
                      <button v-if="r.serial" class="stub-number" @click="emit('show',r.serial)">{{r.reference}}</button>
                      <span v-else class="mono">{{r.reference}}</span>
                    </td>
                    <td class="wide">{{r.recorded??'—'}}</td><td class="wide">{{r.actual??'—'}}</td>
                  </tr>
                </tbody>
              </table>
            </template>
          </RecordSet>
        </div>
      </template>
    </AsyncState>
    <Modal v-if="creating" title="复阅营业卷" :subtitle="volume.label" submit="核对并登记"
      :pending="working" :error="reason" :disabled="!selected.length" @submit="submit" @close="creating=false">
      <div class="stack">
        <div class="form-grid">
          <label v-for="(name,code) in sections" :key="code" class="row-tight">
            <input type="checkbox" :value="code" v-model="selected"
              :disabled="code==='central'&&(!volume.catalogue||!online)">{{name}}
          </label>
        </div>
        <p class="gloss">营业簿按当前记录核对。总目核对需先递送目录并接通中心。</p>
        <label class="field"><span>复阅意见</span><textarea v-model.trim="note" rows="3"/></label>
      </div>
    </Modal>
  </div>
</template>

<style scoped>
.wide { min-width:160px; max-width:250px; white-space:normal; overflow-wrap:anywhere }
</style>
