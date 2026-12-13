<script setup lang="ts">
import { ref } from 'vue'
import { targets, type LeaseBook, type Assignment } from '@/core/mall'
import { today } from '@/core/station'
import { issue } from '@/core/district'
import { useAction, notify } from '@/core/notices'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{lease:LeaseBook;expire?:Assignment}>()
const emit=defineEmits<{done:[];close:[]}>()
const {working,perform,reason}=useAction()
const kind=ref('sku')
const code=ref('')
const first=ref(today.value)
const last=ref(props.expire?.expires||(props.expire?today.value:''))
const priority=ref('')
const share=ref(100)
const source=ref('')
const memo=ref('')
function save(){
  perform(async()=>{
    if(props.expire){
      await issue('mall/assignments/'+props.expire.id+'/expire',{through:last.value})
      notify('已登记最后经营日',props.expire.value)
    }else{
      await issue('mall/leases/'+props.lease.id+'/assign',{
        kind:kind.value,value:code.value,priority:priority.value!==''?Number(priority.value):undefined,
        effective:first.value,expires:last.value||undefined,source:source.value||undefined,
        share_bp:Math.round(Number(share.value)*100),memo:memo.value,
      })
      notify('已登记经营范围',props.lease.trade_name+' · '+code.value)
    }
    emit('done')
  },true)
}
</script>

<template>
  <Modal :title="expire?'登记截止':'登记经营范围'" :subtitle="lease.trade_name+' · '+lease.external_code" submit="登记"
    :error="reason" :pending="working" @submit="save" @close="emit('close')">
    <div class="stack">
      <p v-if="expire">{{targets[expire.kind]}} {{expire.value}}　{{expire.effective}} 起</p>
      <template v-else>
        <div class="form-grid">
          <label class="field"><span>认领方式</span><select v-model="kind">
            <option v-for="(name,k) in targets" :key="k" :value="k">{{name}}</option>
          </select></label>
          <label class="field"><span>{{targets[kind]}}</span><input v-model.trim="code" required></label>
          <label class="field"><span>分摊比例 %</span><input type="number" step="0.01" v-model.number="share" required></label>
          <label class="field"><span>优先级</span><input type="number" v-model="priority" placeholder="按认领方式确定"></label>
          <label class="field"><span>销售来源</span><select v-model="source">
            <option value="">全部渠道</option><option value="pos">柜台</option>
            <option value="mobile">移动端</option><option value="kiosk">自助</option>
          </select></label>
          <label class="field"><span>生效日</span><input v-model="first" type="date" required></label>
        </div>
        <label class="field"><span>登记说明</span><input v-model.trim="memo"></label>
      </template>
      <label class="field"><span>最后经营日</span><input type="date" v-model="last" :required="!!expire"></label>
      <p class="gloss">同优先级按份额分摊，余量归自营。退货按原成交归属冲回。</p>
    </div>
  </Modal>
</template>
