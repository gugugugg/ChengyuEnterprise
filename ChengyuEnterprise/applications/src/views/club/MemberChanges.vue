<script setup lang="ts">
import { doc } from '@/core/rpc'
import { type Profile,memberStatus } from '@/core/club'
import { useList,useRead } from '@/core/lists'
import { stamp } from '@/core/format'
import { storeName } from '@/core/station'
import RecordSet from '@/shared/RecordSet.vue'
import DocRef from '@/shared/DocRef.vue'

interface MemberEvent {
  id:string
  store_id:string
  created_at:string
  operator:string
  kind:string
  field:string
  old:string|null
  new:string|null
  reason:string
}
interface MemberLink {
  id:string
  source_id:string
  source_name:string
  target_id:string
  target_name:string
  created_at:string
  reason:string
}
const props=defineProps<{person:Profile}>()
defineEmits<{open:[key:string]}>()
const source=useList<MemberEvent>(doc('members',props.person.id,'events'),{},{size:10})
const links=useRead<MemberLink[]>(doc('members',props.person.id,'links'))
const types:Record<string,string>={
  merge:'合并转出',receive:'合并转入',owner:'组主变更','join-household':'加入家庭','leave-household':'退出家庭',
  enroll:'会员登记',join:'会员登记',edit:'资料修改',status:'状态变更',tier:'等级变更',address:'地址登记',
  'add-card':'新增卡片','card-status':'卡片变更',card:'卡片登记',created:'建立会籍',register:'注册',
}
const fields:Record<string,string>={
  name:'姓名',phone:'手机',birthday:'生日',email:'邮箱',opt_in:'活动通知',note:'备注',group:'家庭组',
  merged_into:'转入会员',merged_from:'原会员',status:'会员状态',tier:'会籍等级',number:'卡号',favorite_store:'常用门店',
}
function explain(key:string,value:string|null) {
  if (!value) return '—'
  if (key==='opt_in') return Number(value)?'接收':'关闭'
  if (key==='favorite_store') return storeName(value)
  if (key==='status') return memberStatus[value]?.[0]||value
  return value
}
</script>

<template>
  <div class="stack">
    <section class="stack-tight" v-if="links.data.value?.length">
      <h3>合并关系</h3>
      <div class="row-between wrap" v-for="entry in links.data.value" :key="entry.id">
        <div>
          <button class="btn-link" @click="$emit('open',entry.source_id)">{{ entry.source_name }} · {{ entry.source_id }}</button>
          <span class="subtle">　转入　</span>
          <button class="btn-link" @click="$emit('open',entry.target_id)">{{ entry.target_name }} · {{ entry.target_id }}</button>
          <span class="aux">{{ stamp(entry.created_at) }}　{{ entry.reason }}</span>
        </div>
        <DocRef :code="entry.id" label="合并流水"/>
      </div>
    </section>
    <div class="surface">
      <RecordSet :source="source" compact v-slot="{items}" label="暂无资料变更记录">
        <table class="grid-table">
          <thead><tr><th>操作时间</th><th>项目</th><th>变更前</th><th>变更后</th><th>经办人</th></tr></thead>
          <tbody>
            <tr v-for="r in items" :key="r.id">
              <td class="timestamp">{{ stamp(r.created_at) }}<span class="aux">{{ storeName(r.store_id) }}</span></td>
              <td>{{ types[r.kind]||r.kind }}<span class="aux">{{ fields[r.field]||r.field }}</span></td>
              <td>{{ explain(r.field,r.old) }}</td>
              <td class="weight">{{ explain(r.field,r.new) }}</td>
              <td>{{ r.operator }}<span v-if="r.reason" class="aux">{{ r.reason }}</span></td>
            </tr>
          </tbody>
        </table>
      </RecordSet>
    </div>
  </div>
</template>
