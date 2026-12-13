<script setup lang="ts">
import { ref } from 'vue'
import { operator } from '@/core/station'
import { issue } from '@/core/district'
import { notify, useAction } from '@/core/notices'
import type { Loan, RequestInfo } from '@/core/film'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{request:RequestInfo}>()
const emit=defineEmits<{close:[];created:[loan:Loan]}>()
const customer=ref(operator.value)
const reason=ref('')
const related=ref(props.request.related||'')
const copies=ref(1)
const {perform,working,reason:error}=useAction()
function register() {
  perform(async()=>{
    const draft=props.request
    const receipt=await issue<Loan>('films/'+draft.volume+'/request',{
      reason:reason.value,reader:customer.value,serials:draft.serials,folder:draft.folder,
      source:draft.source,copies:copies.value,related:related.value||undefined,
    })
    notify('调阅申请已登记',receipt.pending_since?'线路恢复后可递送 '+receipt.id:receipt.id)
    emit('created',receipt)
  },true)
}
</script>

<template>
  <Modal title="申请调阅" :subtitle="request.label+' · '+request.volume" submit="提交申请"
    :error="error" :pending="working" @close="emit('close')" @submit="register">
    <div class="stack">
      <div class="surface">
        <h3 class="section-heading">申请调阅 {{request.serials.length}} 份原件</h3>
        <div class="short-list">
          <div v-for="(ref,i) in request.references" class="body-line" :key="i">
            <span class="gloss">第 {{request.serials[i]}} 张</span>
            <strong class="mono">{{ref}}</strong>
          </div>
        </div>
      </div>
      <div class="form-grid">
        <label class="field"><span>调阅人</span><input required v-model.trim="customer"></label>
        <label class="field"><span>每件印制联数</span><input type="number" min="0" required v-model.number="copies"></label>
      </div>
      <label class="field"><span>关联业务号</span><input v-model.trim="related" placeholder="可填差异单号、工单或原业务号"></label>
      <label class="field"><span>调阅用途</span><textarea rows="3" required v-model.trim="reason"/></label>
    </div>
  </Modal>
</template>

<style scoped>
.short-list { max-height:190px; overflow:auto }
</style>
