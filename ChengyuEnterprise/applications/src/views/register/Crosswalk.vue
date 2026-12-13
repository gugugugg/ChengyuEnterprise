<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { current, issue } from '@/core/district'
import { columns, subjects, type Format } from '@/core/register'
import { useRead } from '@/core/lists'
import { shop } from '@/core/station'
import { notify, useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'

type Mapping={field:string;source_value:string;value:string;explanation?:string}
type Rules={local:Mapping[];dictionary:Record<string,Record<string,string>>}
const props=defineProps<{initial:string}>()
defineEmits<{close:[]}>()
const {data:formats,error:formatError}=useRead<Format[]>('register/formats',current())
const {working,perform,reason}=useAction()
const id=ref('')
const field=ref('')
const code=ref('')
const value=ref('')
const explanation=ref('')
const format=computed(()=>formats.value?.find(f=>f.profile===id.value))
const path=computed(()=>'register/formats/'+id.value)
const {data,loading,error,refresh}=useRead<Rules>(path,current(),()=>!!id.value)
const mapping=computed(()=>Object.entries(data.value?.dictionary[field.value]||{}))
watch(formats,items=>{
  id.value=(items?.find(f=>f.family===props.initial)||items?.[0])?.profile||''
})
watch(format,f=>{field.value=f?.columns[0]?.[1]||''})
watch(field,()=>{code.value=value.value=explanation.value=''},{flush:'sync'})
function edit(row:Mapping) {
  field.value=row.field
  code.value=row.source_value
  value.value=row.value
  explanation.value=row.explanation||''
}
function save() {
  perform(async()=>{
    await issue(path.value,{field:field.value,from:code.value,to:value.value,explanation:explanation.value})
    notify('已登记字典项',code.value+' → '+value.value)
    code.value=value.value=explanation.value=''
    await refresh()
  },true)
}
</script>

<template>
  <Modal title="旧表字典" :subtitle="shop.name" size="lg" submit="登记对照" :pending="working"
    :error="formatError||reason" @close="$emit('close')" @submit="save">
    <div class="stack">
      <div class="form-grid">
        <label class="field"><span>移交表</span><select v-model="id" required>
          <option v-for="f in formats" :key="f.profile" :value="f.profile">{{subjects[f.family]}} · {{f.name}}</option>
        </select></label>
        <label class="field"><span>栏目</span><select v-model="field" required>
          <option v-for="[name,k] in format?.columns" :key="k" :value="k">{{name}} · {{columns[k]||k}}</option>
        </select></label>
      </div>
      <AsyncState :loading="loading" :error="error" @retry="refresh">
        <div v-if="mapping.length" class="row-tight wrap">
          <span class="gloss">换读规则</span>
          <button type="button" class="btn btn-small" v-for="[before,after] in mapping" :key="before"
            @click="code=before;value=String(after)">{{before}} → {{after}}</button>
        </div>
        <div class="surface" v-if="data?.local.length">
          <div class="section-heading"><h3>本店对照</h3></div>
          <div class="grid-wrap"><table class="grid-table small">
            <thead><tr><th>栏目</th><th>原值</th><th>换读</th><th>依据</th><th></th></tr></thead>
            <tbody>
              <tr v-for="r in data.local" :key="r.field+'-'+r.source_value">
                <td>{{columns[r.field]||r.field}}</td><td>{{r.source_value}}</td><td>{{r.value}}</td>
                <td>{{r.explanation}}</td><td><button type="button" class="btn-link" @click="edit(r)">修订</button></td>
              </tr>
            </tbody>
          </table></div>
        </div>
        <p v-else class="gloss">本店尚无补充对照。同一栏目再次登记相同原值时更新该条。</p>
      </AsyncState>
      <div class="form-grid">
        <label class="field"><span>原值</span><input v-model="code" required></label>
        <label class="field"><span>换读为</span><input v-model="value" required></label>
      </div>
      <label class="field"><span>依据</span><input v-model.trim="explanation"></label>
    </div>
  </Modal>
</template>
