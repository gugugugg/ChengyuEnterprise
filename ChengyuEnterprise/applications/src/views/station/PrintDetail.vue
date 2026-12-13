<script setup lang="ts">
import { ref } from 'vue'
import { doc,post } from '@/core/rpc'
import { storeQuery,storeForm } from '@/core/catalog'
import { stamp } from '@/core/format'
import { useRead } from '@/core/lists'
import { deviceStates } from '@/core/equipment'
import { type JobDetail,type JobView,type PrintJob,type Stub,printTitles } from '@/core/paperDesk'
import { notify,useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import Ask from '@/shared/Ask.vue'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{close:[];changed:[]}>()
const target=doc('devices/jobs',props.id)
const {data:row,loading,error,refresh}=useRead<JobDetail>(target,storeQuery)
const {data:layout}=useRead<JobView>(target+'/preview',storeQuery)
const spoiling=ref<Stub>()
const confirm=ref('')
const {perform,working}=useAction()
function changed() {
  refresh()
  emit('changed')
}
async function process(operation:string,reason='') {
  const result=await post<PrintJob>(target+'/'+operation,{...storeForm(),reason})
  notify(result.id===props.id?'打印任务已更新':'已生成补打任务',result.id)
  changed()
}
async function voidPaper(reason:string) {
  await post(doc('devices/stubs',String(spoiling.value!.seq),'void'),{...storeForm(),reason})
  notify('出纸存根已作废')
  changed()
}
</script>

<template>
  <Modal title="打印任务" :subtitle="id" size="lg" @close="emit('close')">
    <AsyncState :loading="loading&&!row" :error="error" @retry="refresh">
      <div v-if="row" class="stack-wide">
        <dl class="detail-grid three">
          <div><dt>模板</dt><dd>{{ printTitles[row.template] }}</dd></div>
          <div><dt>单据</dt><dd class="mono">{{ row.order_id }}</dd></div>
          <div><dt>任务状态</dt><dd><StateTag :value="row.status" :terms="deviceStates"/></dd></div>
          <div><dt>发起时间</dt><dd>{{ stamp(row.created_at) }}</dd></div>
          <div><dt>打印进度</dt><dd>已确认 {{ row.printed }} / {{ row.copies }} 联</dd></div>
          <div><dt>发送情况</dt><dd>已发 {{ row.sends }} 联，分 {{ row.attempts }} 次</dd></div>
          <div v-if="row.reason" class="span-all"><dt>备注</dt><dd>{{ row.reason }}</dd></div>
        </dl>
        <p class="warning" v-if="row.last_error">{{ row.last_error }}</p>
        <div class="stack-tight" v-if="row.stubs.length">
          <h3>设备存根</h3>
          <div class="grid-wrap line"><table class="grid-table">
            <thead><tr><th>流水号</th><th>时间</th><th>联次</th><th>纸长</th><th>状态</th><th></th></tr></thead>
            <tbody><tr v-for="s in row.stubs" :key="s.seq">
              <td>{{ s.seq }}</td><td>{{ stamp(s.at_time) }}</td><td>{{ s.copy_index }}</td><td>{{ s.length_mm }} mm</td>
              <td><StateTag :value="s.state" :terms="deviceStates"/></td>
              <td><button v-if="s.state!=='void'" class="btn-link" @click="spoiling=s">作废存根</button></td>
            </tr></tbody>
          </table></div>
        </div>
        <div class="stack-tight">
          <h3 class="row-between">当前版式 <small class="subtle" v-if="layout">每份约 {{ layout.length_mm }} mm</small></h3>
          <pre>{{ layout?.lines.join('\n')||row.text }}</pre>
        </div>
      </div>
    </AsyncState>
    <template #actions>
      <button v-if="row?.status==='queued'" class="btn" @click="confirm='cancel'">取消任务</button>
      <button v-if="row?.status==='sent'" class="btn-primary" @click="perform(()=>process('confirm'))" :disabled="working">取回回执</button>
      <button v-if="row?.status==='queued'" class="btn-primary" @click="perform(()=>process('retry'))" :disabled="working">重新发送</button>
      <button v-if="row?.status==='printed'" class="btn-primary" @click="confirm='retry'">补打一份</button>
      <button class="btn" @click="emit('close')">关闭</button>
    </template>
    <Ask v-if="spoiling" :title="'作废第 '+spoiling.copy_index+' 联'" :subtitle="'存根流水号 '+spoiling.seq" memo="作废原因" danger
      submit="确认作废" :operation="voidPaper" @close="spoiling=undefined">
      <p>该联已出纸，作废存根不会撤销销售单据。</p>
    </Ask>
    <Ask v-if="confirm" :title="confirm==='retry'?'补打凭据':'取消任务'" :subtitle="id" :danger="confirm==='cancel'"
      :memo="confirm==='retry'?'补打原因':undefined" submit="确认" :operation="memo=>process(confirm,memo)" @close="confirm=''">
      <p>{{ confirm==='retry'?'按当前门店设置补印一份。':'任务取消后不再自动发送。' }}</p>
    </Ask>
  </Modal>
</template>

<style scoped>
pre { padding:16px; background:var(--light); border-radius:8px; white-space:pre-wrap; overflow-wrap:anywhere }
</style>
