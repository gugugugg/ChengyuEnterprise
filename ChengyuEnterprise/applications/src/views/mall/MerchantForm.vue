<script setup lang="ts">
import { reactive } from 'vue'
import { accounts, type Enterprise } from '@/core/mall'
import { issue } from '@/core/district'
import { currency, today } from '@/core/station'
import { amountStep, fromMinor, toMinor, units } from '@/core/format'
import { notify, useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{record?:Enterprise}>()
const emit=defineEmits<{close:[];saved:[id:string]}>()
const old=props.record
const draft=reactive({
  name:old?.name||'',alias:old?.alias||'',registration:old?.registration||'',
  group_code:old?.group_code||'',category:old?.category||'',
  legal_name:old?.legal_name||'',contact:old?.contact||'',phone:old?.phone||'',
  address:old?.address||'',collector:old?.collector||'bank',
  base_currency:old?.base_currency||currency.value,opened:old?.opened||today.value,
  minimum:fromMinor(old?.minimum||0,old?.base_currency||currency.value),
  combine:old?Boolean(old.combine):true,hold:Boolean(old?.hold),memo:'',
})
const {perform,working,reason}=useAction()
function save(){
  perform(async()=>{
    const path=old?'mall/tenants/'+old.id+'/amend':'mall/tenants'
    const account=await issue<Enterprise>(path,{
      ...draft,minimum:toMinor(draft.minimum,draft.base_currency),
      combine:Number(draft.combine),hold:Number(draft.hold),
      group_code:draft.group_code||old?.id,alias:draft.alias||draft.name,
    })
    notify(old?'商户资料已变更':'商户已开户',account.id)
    emit('saved',account.id)
  },true)
}
</script>

<template>
  <Modal size="lg" :title="old?'变更商户资料':'商户开户'" :subtitle="old?.id||'招商科　·　往来立户'"
    :submit="old?'保存变更':'确认开户'" :pending="working" :error="reason" @close="emit('close')" @submit="save">
    <div class="stack">
      <div class="form-grid three">
        <label class="field span-2"><span class="required">企业名称</span>
          <input required v-model.trim="draft.name" placeholder="营业执照全称" autofocus>
        </label>
        <label class="field"><span>商户简称</span><input v-model.trim="draft.alias"></label>
        <label class="field"><span>营业登记号</span><input v-model.trim="draft.registration"></label>
        <label class="field"><span>经营类别</span><input v-model.trim="draft.category" placeholder="如烘焙"></label>
        <label class="field"><span>商户组</span><input v-model.trim="draft.group_code" placeholder="留空按本户独立结算"></label>
        <label class="field"><span>法人代表</span><input v-model.trim="draft.legal_name"></label>
        <label class="field"><span class="required">联系人</span><input required v-model.trim="draft.contact"></label>
        <label class="field"><span>联络电话</span><input v-model.trim="draft.phone" type="tel"></label>
        <label class="field span-all"><span>往来地址</span><input v-model.trim="draft.address"></label>
      </div>
      <h3>结算约定</h3>
      <div class="form-grid">
        <label class="field"><span>首个营业日</span><input type="date" required v-model="draft.opened"></label>
        <label class="field"><span>记账币种</span>
          <select v-model="draft.base_currency">
            <option v-for="(label,k) in units" :key="k" :value="k">{{label}} · {{k}}</option>
          </select>
        </label>
        <label class="field"><span>收款方式</span>
          <select v-model="draft.collector">
            <option v-for="(label,k) in accounts" :key="k" :value="k">{{label}}</option>
          </select>
        </label>
        <label class="field"><span>最低付款额 · {{draft.base_currency}}</span>
          <input type="number" min="0" :step="amountStep(draft.base_currency)" v-model="draft.minimum" required>
        </label>
        <label class="field-inline"><input v-model="draft.combine" type="checkbox">同组允许合并结算</label>
        <label v-if="old" class="field-inline"><input v-model="draft.hold" type="checkbox">暂缓本户结款</label>
        <label v-if="old" class="field span-all"><span>变更说明</span>
          <textarea rows="2" v-model.trim="draft.memo" placeholder="联系变更、暂缓原因或恢复依据"></textarea>
        </label>
      </div>
    </div>
  </Modal>
</template>
