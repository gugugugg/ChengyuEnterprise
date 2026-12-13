<script setup lang="ts">
import { computed,ref,shallowRef,watch } from 'vue'
import { Calculator } from 'lucide-vue-next'
import { type Estimate,type StatementDetail,calculation } from '@/core/forex'
import { shopId,stores,operator,today } from '@/core/station'
import { post,doc } from '@/core/rpc'
import { notify,useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import StatementAmounts from './StatementAmounts.vue'

const props=defineProps<{store?:string;month?:string;original?:StatementDetail}>()
const emit=defineEmits<{saved:[r:StatementDetail];close:[]}>()
const location=ref(props.original?.store_id||props.store||shopId.value)
const period=ref(props.original?.month||props.month||today.value.slice(0,7))
const method=ref(props.original?.method||'closing')
const cutoff=ref(props.original?.cutoff||'')
const note=ref('')
const preview=shallowRef<Estimate>()
const {working,reason,perform}=useAction()
const args=computed(()=>({
  store_id:location.value,month:period.value,method:method.value,cutoff:cutoff.value||undefined,
}))
watch(args,()=>{preview.value=undefined;reason.value=''})
watch(period,()=>{cutoff.value=''})
const run=()=>perform(async()=>{
  const source=args.value
  const data=await post<Estimate>('settlements/preview',source)
  if (source===args.value) preview.value=data
},true)
function save() {
  if (!preview.value) return run()
  perform(async()=>{
    const target=props.original?doc('settlements',props.original.id,'recalculate'):'settlements'
    const r=await post<StatementDetail>(target,{...args.value,operator:operator.value,note:note.value})
    notify(props.original?'结算单已重算':'已编制月结单',r.id)
    emit('saved',r)
  },true)
}
</script>

<template>
  <Modal size="lg" :title="original?'重算月结单':'编制月结单'" :subtitle="original?.id"
    :submit="preview?(original?'更新草稿':'生成草稿'):'计算并预览'" :pending="working" :error="reason" @submit="save" @close="$emit('close')">
    <div class="stack">
      <div class="form-grid">
        <label class="field">营业机构
          <select v-model="location" required :disabled="!!original">
            <option v-for="s in stores" :key="s.id" :value="s.id">{{ s.name }} · {{ s.currency }}</option>
          </select>
        </label>
        <label class="field">结算月份<input type="month" v-model="period" required :readonly="!!original"></label>
        <label class="field">折算方式
          <select v-model="method" :disabled="!!original">
            <option v-for="(name,key) in calculation" :key :value="key">{{ name }}</option>
          </select>
        </label>
        <label class="field">截止日
          <input type="date" v-model="cutoff" :min="period+'-01'">
          <small>留空按当地营业日或月末结算。</small>
        </label>
      </div>
      <StatementAmounts v-if="preview" :data="preview" live/>
      <label class="field">编制说明<textarea rows="2" v-model.trim="note"/></label>
    </div>
    <template #leading>
      <button v-if="preview" class="btn-link" type="button" :disabled="working" @click="run"><Calculator :size="16"/>更新预览</button>
    </template>
  </Modal>
</template>
