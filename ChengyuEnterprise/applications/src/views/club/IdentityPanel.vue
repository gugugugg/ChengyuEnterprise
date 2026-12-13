<script setup lang="ts">
import { ref } from 'vue'
import { Contact, CreditCard, MapPin, Plus } from 'lucide-vue-next'
import { useRead } from '@/core/lists'
import { doc,post } from '@/core/rpc'
import { storeForm,storeQuery } from '@/core/catalog'
import {
  type Profile,type IdentityCard,type Address,type TierHistory,cardKinds,cardStatus,tierNames,sources,
} from '@/core/club'
import { joinText,shortDate,money } from '@/core/format'
import { storeName,today,workstation } from '@/core/station'
import { useAction,notify } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'
import DocRef from '@/shared/DocRef.vue'
import Ask from '@/shared/Ask.vue'
import AddressForm from './AddressForm.vue'

const props=defineProps<{person:Profile}>()
const emit=defineEmits<{changed:[value?:Profile]}>()
const {working,perform,reason}=useAction()
const status=useRead<TierHistory>(()=>doc('members',props.person.id,'tier'),storeQuery)
const operation=ref('')
const number=ref('')
const note=ref('')
const card=ref<IdentityCard>()
const position=ref<Address>()
const actionLabels:Record<string,string>={add:'签发新卡',replace:'更换卡片',lose:'挂失卡片',restore:'解除挂失',close:'注销卡片'}
const tier=ref(props.person.tier)
const until=ref((Number(today.value.slice(0,4))+1)+'-12-31')
function change(action:string,item?:IdentityCard) {
  number.value=note.value=reason.value=''
  card.value=item
  operation.value=action
}
function finished(value?:Profile) {
  operation.value=''
  emit('changed',value)
  status.refresh()
}
function submit() {
  perform(async()=>{
    const base=doc('members',props.person.id,'cards')
    const endpoint=card.value?doc(base,card.value.number):base
    const values=card.value?{action:operation.value,new_number:number.value}:{number:number.value,remark:note.value}
    const result=await post<Profile>(endpoint,{...storeForm(),...values})
    notify('卡片状态已更新',props.person.name)
    finished(result)
  },true)
}
function grade() {
  perform(async()=>{
    const result=await post<Profile>(doc('members',props.person.id,'tier'),{
      ...storeForm(),tier:tier.value,start:today.value,until:until.value,reason:note.value,
    })
    notify('已调整为'+result.tier,result.name)
    finished(result)
  },true)
}
function address(target?:Address,remove=false) {
  position.value=target
  operation.value=remove?'remove':'address'
}
async function remove() {
  const path=doc(doc('members',props.person.id,'addresses'),position.value!.id)
  const result=await post<Profile>(path,{...storeForm(),disabled:1})
  finished(result)
}
</script>

<template>
  <div class="stack-wide">
    <dl class="detail-grid three">
      <div><dt>登记门店</dt><dd>{{ storeName(person.store_id) }}</dd></div>
      <div><dt>常用门店</dt><dd>{{ storeName(person.favorite_store) }}</dd></div>
      <div><dt>来源</dt><dd>{{ sources[person.source] || person.source }}</dd></div>
      <div><dt>生日</dt><dd>{{ shortDate(person.birthday) }}</dd></div>
      <div><dt>邮箱</dt><dd>{{ person.email || '—' }}</dd></div>
      <div><dt>活动通知</dt><dd>{{ person.opt_in?'已订阅':'未订阅' }}</dd></div>
      <div v-if="person.note" class="span-all"><dt>服务备注</dt><dd>{{ person.note }}</dd></div>
    </dl>
    <div class="notch row-between wrap">
      <span class="row">
        <Contact :size="17"/>{{ person.tier }}
        <template v-if="status.data.value?.next">
          距{{ status.data.value.next.name }}还需消费 {{ money(status.data.value.to_next,person.currency,true) }}
        </template>
      </span>
      <button v-if="workstation.role==='hq'&&person.status==='active'" class="btn-link" @click="change('tier')">调整等级</button>
    </div>
    <div class="row-between wrap">
      <h3 class="row-tight"><CreditCard :size="17"/>会员卡片</h3>
      <button v-if="person.status==='active'" class="btn-link" @click="change('add')"><Plus :size="15"/>签发新卡</button>
    </div>
    <div v-if="person.cards.length" class="grid-wrap line">
      <table class="grid-table small">
        <thead><tr><th>卡号</th><th>种类</th><th>签发时间</th><th>状态</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="r in person.cards" :key="r.number">
            <td><DocRef :code="r.number" label="卡号"/><span v-if="r.successor" class="aux">新卡 {{ r.successor }}</span></td>
            <td class="nowrap">{{ cardKinds[r.kind] || r.kind }}</td>
            <td class="timestamp">{{ shortDate(r.opened) }}</td>
            <td><StateTag :value="r.status" :terms="cardStatus"/></td>
            <td>
              <div v-if="person.status==='active' && ['active','lost'].includes(r.status)" class="row-buttons">
                <button v-if="r.status==='lost'" class="btn-link" @click="change('restore',r)">解挂</button>
                <button v-else class="btn-link" @click="change('lose',r)">挂失</button>
                <button class="btn-link" @click="change('replace',r)">换卡</button>
                <button class="btn-link danger" @click="change('close',r)">注销</button>
              </div>
              <span v-else>—</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <span v-else class="subtle">没有关联卡片</span>
    <div class="row-between">
      <h3 class="row-tight"><MapPin :size="17"/>收货地址</h3>
      <button v-if="person.status==='active'" class="btn-link" @click="address()"><Plus :size="15"/>添加地址</button>
    </div>
    <div class="row-between wrap" v-for="r in person.addresses" :key="r.id">
      <div class="stack-tight">
        <div class="row"><b>{{ r.name }}　{{ r.phone }}</b>{{ r.label }}<span v-if="r.preferred" class="tag teal">默认</span></div>
        <span class="subtle">{{ joinText([r.city,r.street,r.postcode],' ') }}</span>
      </div>
      <div class="row-buttons" v-if="person.status==='active'">
        <button class="btn-link" @click="address(r)">编辑</button>
        <button class="btn-link danger" @click="address(r,true)">移除</button>
      </div>
    </div>
    <span v-if="!person.addresses.length" class="subtle">尚未登记收货地址。</span>
  </div>

  <Modal
    v-if="actionLabels[operation]" :title="actionLabels[operation]" :subtitle="person.name+' · '+person.id"
    size="sm" :submit="actionLabels[operation]" :danger="operation==='close'" :pending="working" :error="reason"
    @close="operation=''" @submit="submit"
  >
    <div class="stack-wide">
      <p v-if="card">当前卡号　<DocRef :code="card.number" label="卡号"/></p>
      <label class="field" v-if="['add','replace'].includes(operation)">
        <span class="required">新卡号</span><input v-model.trim="number" required autofocus placeholder="扫描或输入新卡号">
      </label>
      <label class="field" v-if="operation==='add'"><span>备注</span><input v-model="note"></label>
      <p class="notch warn" v-if="['close','replace'].includes(operation)">确认后原卡将停止使用。</p>
    </div>
  </Modal>
  <Modal
    v-if="operation==='tier'" size="sm" title="调整等级" :subtitle="person.name+' · '+person.tier"
    submit="确认调整" :pending="working" :disabled="!note.trim()||tier===person.tier" :error="reason" @close="operation=''" @submit="grade"
  >
    <div class="stack">
      <label class="field">
        <span>新等级</span><select v-model="tier"><option v-for="t in tierNames" :key="t">{{ t }}</option></select>
      </label>
      <label class="field"><span>有效至</span><input type="date" v-model="until" required :min="today"></label>
      <label class="field"><span>调整原因</span><textarea v-model="note" rows="2" required/></label>
    </div>
  </Modal>
  <AddressForm v-if="operation==='address'" :person="person" :address="position" @close="operation=''" @saved="finished()"/>
  <Ask v-if="operation==='remove'&&position" title="移除地址" :subtitle="position.name" submit="移除" :operation="remove" danger @close="operation=''">
    <p>{{ position.city }} {{ position.street }}</p>
  </Ask>
</template>
