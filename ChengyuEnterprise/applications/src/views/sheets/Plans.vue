<script setup lang="ts">
import { ref } from 'vue'
import { current, issue } from '@/core/district'
import { useAction, notify } from '@/core/notices'
import { useList } from '@/core/lists'
import { useJump } from '@/core/params'
import { stamp } from '@/core/format'
import { address,formats,ranges,type Schedule } from '@/core/workbooks'
import { cycles } from '@/core/work'
import RecordSet from '@/shared/RecordSet.vue'

const emit=defineEmits<{locate:[id:string];changed:[]}>()
const jump=useJump()
const {working,perform}=useAction()
const active=ref('')
const list=useList<Schedule>('forms/subscriptions',current(()=>({active:active.value})))
function toggle(s:Schedule){
  perform(async()=>{
    await issue('work/schedules/'+s.id+'/activate',{active:!s.active})
    notify(s.active?'暂停送达':'恢复送达',s.title)
    list.refresh()
    emit('changed')
  })
}
defineExpose({refresh:list.refresh})
</script>

<template>
  <div class="tools">
    <select v-model="active" aria-label="订阅状态">
      <option value="">全部</option><option value="1">启用</option><option value="0">停用</option>
    </select>
    <span class="grow"/>
    <button class="btn-link" @click="jump.move('/hq/tasks',{tab:'plans'})">值班室运行日历</button>
  </div>
  <RecordSet :source="list" label="暂无周期报表">
    <template #default="{items}">
      <div class="grid-wrap">
        <table class="grid-table">
          <thead><tr><th>主题</th><th>收件岗</th><th>发送安排</th><th>下次送达</th><th>上次派工</th><th>操作</th></tr></thead>
          <tbody><tr v-for="r in items" :key="r.id">
            <td><b>{{r.title}}</b><p class="subtle">{{formats[r.format]}} · {{ranges[String(r.parameters.range)]||'指定期间'}}</p></td>
            <td class="recipients">{{r.recipients.map(address).join('、')}}</td>
            <td>{{cycles[r.repeat_mode]}}　{{r.first_at}}<p class="subtle">{{r.zone}}</p></td>
            <td>{{r.active?stamp(r.next_tick):'已停用'}}<p class="subtle">已派 {{r.issued}} 期</p></td>
            <td><button class="btn-link" v-if="r.last_task" @click="jump.move('/hq/tasks',{id:r.last_task})">{{stamp(r.last_tick)}}</button>
              <span v-else>—</span></td>
            <td><div class="actions">
              <button class="btn-link" :disabled="working" @click="toggle(r)">{{r.active?'停发':'恢复'}}</button>
              <button class="btn-link" @click="emit('locate',r.id)">查回单</button>
            </div></td>
          </tr></tbody>
        </table>
      </div>
    </template>
  </RecordSet>
</template>

<style scoped>
.recipients { max-width: 18em; white-space: normal }
</style>
