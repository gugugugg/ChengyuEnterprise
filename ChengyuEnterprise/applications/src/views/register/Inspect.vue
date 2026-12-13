<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { issue, current } from '@/core/district'
import { columns, subjects, type Sheet } from '@/core/register'
import { scopes, type Trial, type Plan, type Report } from '@/core/pilots'
import { today } from '@/core/station'
import { useAction, notify } from '@/core/notices'
import { useList, useRead } from '@/core/lists'
import { numeric } from '@/core/format'
import Modal from '@/shared/Modal.vue'
import Selection from './Selection.vue'

const props=defineProps<{trial?:string;initial?:string}>()
const emit=defineEmits<{close:[];done:[id:string]}>()
const {working,perform,reason}=useAction()
const desk=ref('')
const id=ref(props.trial||'')
const family=ref(props.initial||'')
const scope=ref('installed')
const day=ref(today.value)
const criteria=ref<Sheet>({})
const limit=ref(false)
const fields=ref<string[]>([])
const plans=useList<Trial>('pilots',current(()=>({desk:desk.value})),{enabled:()=>!props.trial,size:60})
const {data,error}=useRead<Plan>(()=>'pilots/'+id.value,current(),()=>!!id.value)
const families=computed(()=>Array.from(new Set(data.value?.services.map(s=>s.family))))
const available=computed(()=>data.value?.copies.find(c=>c.family===family.value))
const basic:Record<string,string[]>={
  item:['name','unit','price','cost','tax_bp','active','barcode','sale_pack','weighted','category','supplier','size','origin','shelf_days'],
  member:['name','phone','tier','region','birthday','status','currency','favorite_store','opt_in'],
  vendor:['name','contact','phone','address','status','region','grade','terms','currency'],
  campaign:['name','status','starts','ends','tier','sku','category','amount','kind'],
}
watch(families,list=>{
  if(list.length&&!list.includes(family.value))family.value=list[0]
})
watch(family,()=>{fields.value=[]})
function inspect(){
  perform(async()=>{
    const report=await issue<Report>('pilots/'+id.value+'/surveys',{
      family:family.value,scope:scope.value,criteria:criteria.value,as_of:day.value,
      fields:limit.value?fields.value:undefined,
    })
    notify('点收 '+numeric(report.inspected)+' 项','待办 '+numeric(report.pending)+' 行 · '+report.name)
    emit('done',report.id)
  },true)
}
</script>

<template>
  <Modal title="发起点收" :subtitle="data?.name" size="xl" submit="点收并列单"
    :disabled="!id||!family||(limit&&!fields.length)" :pending="working"
    :error="reason||error||plans.error.value" @submit="inspect" @close="emit('close')">
    <div class="split-fields">
      <div class="stack">
        <template v-if="!trial">
          <label class="field"><span>按桌号查找</span><input v-model.trim="desk" placeholder="全部领用桌" @input="id=''"></label>
          <label class="field"><span>柜组安排</span><select v-model="id" required>
            <option value="">选择已经登记的安排</option>
            <option v-for="r in plans.items.value" :key="r.id" :value="r.id">{{r.name}} · {{r.desk}} · {{r.id}}</option>
          </select></label>
          <div class="row-between" v-if="plans.pages.value>1">
            <button type="button" class="btn-link" :disabled="plans.page.value===1" @click="plans.page.value--">上一页</button>
            <button type="button" class="btn-link" :disabled="plans.page.value===plans.pages.value" @click="plans.page.value++">下一页</button>
          </div>
        </template>
        <div class="form-grid">
          <label class="field"><span>资料类别</span><select v-model="family" required>
            <option v-for="k in families" :key="k" :value="k">{{subjects[k]}}</option>
          </select></label>
          <label class="field"><span>点收日</span><input v-model="day" type="date" required></label>
        </div>
        <label class="field"><span>核对范围</span><select v-model="scope">
          <option v-for="(name,key) in scopes" :key="key" :value="key">{{name}}</option>
        </select></label>
        <p class="gloss" v-if="available">{{available.title}}　领取至流水 {{available.last_release}}</p>
        <p v-else-if="data" class="gloss">{{data.desk}} 尚未登记这类领用。</p>
        <label class="row-tight"><input v-model="limit" type="checkbox">只核对指定栏目</label>
        <div class="form-grid" v-if="limit">
          <label class="row-tight" v-for="k in basic[family]" :key="k">
            <input v-model="fields" :value="k" type="checkbox">{{columns[k]||k}}
          </label>
        </div>
      </div>
      <div class="stack">
        <h3>筛选资料</h3>
        <Selection :family="family" v-model="criteria"/>
      </div>
    </div>
  </Modal>
</template>
