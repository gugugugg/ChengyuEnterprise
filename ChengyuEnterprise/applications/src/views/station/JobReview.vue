<script setup lang="ts">
import { computed,ref } from 'vue'
import { useWork,workQuery,workPost,jobStore,reportValue,type Review } from '@/core/work'
import { useList } from '@/core/lists'
import { doc } from '@/core/rpc'
import { notify,useAction } from '@/core/notices'
import { numeric,stamp } from '@/core/format'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{task:string}>()
const emit=defineEmits<{close:[]}>()
const work=useWork()
const source=useList<Review>('work/reviews',()=>({...workQuery(),task:props.task,status:'waiting'}))
const review=computed(()=>source.items.value[0])
const decision=ref('approve')
const memo=ref('')
const {working,reason,perform}=useAction()
function submit() {
  perform(async()=>{
    await workPost(doc('work/reviews',review.value.id,'respond'),{decision:decision.value,memo:memo.value})
    notify(decision.value==='approve'?'复核通过':'已退回',props.task)
    emit('close')
    work.refresh()
  },true)
}
</script>

<template>
  <Modal title="主管复核" :subtitle="task" size="lg" submit="提交复核" :pending="working" :error="reason"
    :disabled="!review" @submit="submit" @close="$emit('close')">
    <AsyncState :loading="source.loading.value" :error="source.error.value" :empty="!review" label="已无待办复核单" @retry="source.refresh()">
      <div class="stack-wide" v-if="review">
        <div class="row-between wrap">
          <h2>{{ review.title }}</h2>
          <span>{{ stamp(review.issued) }}　{{ numeric(review.summary.count) }} 项</span>
        </div>
        <div v-if="review.summary.sample?.length" class="stack-tight">
          <h3>抽样预览</h3>
          <div class="grid-wrap line"><table class="grid-table">
            <thead><tr><th v-for="label in review.summary.headings" :key="label">{{ label }}</th></tr></thead>
            <tbody><tr v-for="(item,index) in review.summary.sample" :key="index">
              <td v-for="k in review.summary.fields" :key="k">{{ reportValue(item[k],k,jobStore.currency) }}</td>
            </tr></tbody>
          </table></div>
        </div>
        <button type="button" v-if="review.summary.document_id" class="btn-link" @click="work.document(review.summary.document_id)">查阅完整附件</button>
        <div class="row-wide">
          <label class="field-inline"><input type="radio" v-model="decision" value="approve">通过</label>
          <label class="field-inline"><input type="radio" v-model="decision" value="reject">退回</label>
        </div>
        <label class="field">复核意见<textarea v-model.trim="memo" :required="decision==='reject'" rows="2"/></label>
      </div>
    </AsyncState>
  </Modal>
</template>
