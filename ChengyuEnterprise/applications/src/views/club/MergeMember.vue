<script setup lang="ts">
import { ref,shallowRef,watch } from 'vue'
import { doc,post } from '@/core/rpc'
import { type Member,type Profile } from '@/core/club'
import { money,numeric } from '@/core/format'
import { storeForm } from '@/core/catalog'
import { useAction,notify } from '@/core/notices'
import MemberLookup from '@/shared/MemberLookup.vue'
import Modal from '@/shared/Modal.vue'

interface Estimate extends Pick<Member,'balance'|'points'|'tier'|'currency'|'lifetime_spend'|'lifetime_visits'> {
  target_id:string
  target_name:string
  transferred_balance:number
  transferred_points:number
}
const props=defineProps<{person:Profile}>()
const emit=defineEmits<{close:[];saved:[target:string]}>()
const target=shallowRef<Member>()
const result=shallowRef<Estimate>()
const {reason,perform,working}=useAction()
const remark=ref('客户申请合并')
watch(target,()=>{
  result.value=undefined
  reason.value=''
})
function confirm() {
  perform(async()=>{
    const values={...storeForm(),target_id:target.value?.id,reason:remark.value}
    if (!result.value) {
      result.value=await post<Estimate>(doc('members',props.person.id,'merge-preview'),values)
      return
    }
    const receipt=await post<Profile&{merge_id:string}>(doc('members',props.person.id,'merge'),values)
    notify('会员已合并',receipt.merge_id)
    emit('saved',receipt.id)
  },true)
}
</script>

<template>
  <Modal title="合并会员" :subtitle="'转出会籍　'+person.name+' · '+person.id"
    :submit="result?'确认合并':'预览合并'" :danger="!!result" :disabled="!target" :pending="working" :error="reason"
    @close="$emit('close')" @submit="confirm">
    <div class="stack-wide">
      <div class="field"><span class="required">保留的会员</span>
        <MemberLookup v-model="target" autofocus :disabled="working"/>
        <span class="gloss">余额、积分、有效卡片与未用券一并转入。合并后原会籍将停止使用。</span>
      </div>
      <div class="grid-wrap line" v-if="target">
        <table class="grid-table">
          <thead><tr><th>项目</th><th class="num">转出会籍</th><th class="num">接收前</th><th class="num" v-if="result">合并后</th></tr></thead>
          <tbody>
            <tr><td>储值余额</td><td class="num">{{ money(person.balance,person.currency,true) }}</td>
              <td class="num">{{ money(target.balance,target.currency,true) }}</td>
              <td class="num weight" v-if="result">{{ money(result.balance,result.currency,true) }}</td></tr>
            <tr><td>积分</td><td class="num">{{ numeric(person.points) }}</td><td class="num">{{ numeric(target.points) }}</td>
              <td class="num weight" v-if="result">{{ numeric(result.points) }}</td></tr>
            <tr><td>等级</td><td class="num">{{ person.tier }}</td><td class="num">{{ target.tier }}</td>
              <td class="num weight" v-if="result">{{ result.tier }}</td></tr>
            <tr><td>累计消费</td><td class="num">{{ money(person.lifetime_spend,person.currency) }}</td>
              <td class="num">{{ money(target.lifetime_spend,target.currency) }}</td>
              <td class="num weight" v-if="result">{{ money(result.lifetime_spend,result.currency) }}</td></tr>
          </tbody>
        </table>
      </div>
      <label class="field"><span class="required">合并原因</span><input v-model.trim="remark" required></label>
      <p class="warning" v-if="result">确认保留 {{ result.target_name }} 的档案 {{ result.target_id }}？合并后不可拆分。</p>
    </div>
  </Modal>
</template>
