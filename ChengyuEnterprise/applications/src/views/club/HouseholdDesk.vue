<script setup lang="ts">
import { computed,ref,shallowRef } from 'vue'
import { ArrowLeftRight, Crown, Plus, Printer, UserPlus } from 'lucide-vue-next'
import { doc,get,post } from '@/core/rpc'
import { storeForm,storeQuery } from '@/core/catalog'
import { type Household,type Member,memberStatus } from '@/core/club'
import { numeric,shortDate } from '@/core/format'
import { notify,useAction } from '@/core/notices'
import { printSheets } from '@/core/paper'
import { shopId,shop,today } from '@/core/station'
import Ask from '@/shared/Ask.vue'
import DocRef from '@/shared/DocRef.vue'
import Modal from '@/shared/Modal.vue'
import MemberLookup from '@/shared/MemberLookup.vue'
import StateTag from '@/shared/StateTag.vue'

type Relative=Household['members'][number]
const emit=defineEmits<{close:[];changed:[]}>()
const group=shallowRef<Household>()
const key=ref('')
const account=shallowRef<Member>()
const action=ref('')
const name=ref('')
const note=ref('')
const relation=ref('家人')
const limit=ref<number|''>('')
const shared=ref(true)
const selected=shallowRef<Relative>()
const source=ref('')
const target=ref('')
const amount=ref<number|''>('')
const {working,reason,perform}=useAction()
const active=computed(()=>(group.value?.members||[]).filter(r=>r.status==='active'))
const giver=computed(()=>active.value.find(r=>r.member_id===source.value))
const available=computed(()=>{
  const m=giver.value
  if (!m) return 0
  return Math.min(m.points,m.allowance??m.points)
})
const shelf='club.groups.'+shopId.value
type Shortcut={id:string;title:string}
const recents=ref<Shortcut[]>(JSON.parse(localStorage.getItem(shelf)||'[]'))
function remember(row:Household) {
  group.value=row
  key.value=row.id
  const others=recents.value.filter(x=>x.id!==row.id)
  recents.value=[{id:row.id,title:row.title},...others].slice(0,8)
  localStorage.setItem(shelf,JSON.stringify(recents.value))
}
function read(id:string) {
  perform(async()=>remember(await get<Household>(doc('households',id),storeQuery())),true)
}
function open(view:string,member?:Relative) {
  reason.value=''
  account.value=undefined
  action.value=view
  selected.value=member
  name.value=note.value=target.value=''
  relation.value='家人'
  shared.value=true
  limit.value=amount.value=''
  source.value=member?.member_id||group.value?.owner_id||''
}
function state(view:string) {
  return ({create:'新建家庭组',join:'添加成员',owner:'移交组主',leave:'移出家庭',share:'积分转赠'} as Record<string,string>)[view]
}
async function change(values:object) {
  const path=action.value==='create'?'households':doc('households',group.value!.id,action.value)
  const result=await post<Household>(path,{...storeForm(),...values})
  remember(result)
  notify(state(action.value)+'成功',result.id)
  open('')
  emit('changed')
}
function submit() {
  perform(async()=>{
    if (action.value==='create') await change({owner_id:account.value!.id,title:name.value,shared:shared.value,note:note.value})
    if (action.value==='join') await change({member_id:account.value!.id,relation:relation.value,allowance:limit.value===''?null:limit.value})
    if (action.value==='share') await change({source_id:source.value,target_id:target.value,points:amount.value})
  },true)
}
function allowance(value:number|null) {
  return value?numeric(value)+' 分':'不限'
}
function print() {
  const r=group.value!
  printSheets({
    title:'家庭组登记联',meta:[shop.value.name+'　'+today.value,r.title+'　'+r.id],
    columns:['姓名','会员编号','关系','身份','加入日期','积分','月转赠上限'],
    rows:r.members.map(m=>[m.name,m.member_id,m.relation,r.owner_id===m.member_id?'组主':'成员',shortDate(m.joined),m.points,allowance(m.allowance)]),
    after:['积分共享　'+(r.shared?'已开启':'未开启'),'经办人　　　　　　　　　客户签字'],
  })
}
</script>

<template>
  <Modal title="家庭组" :subtitle="shop.name" size="lg" @close="$emit('close')" :error="action?'':reason">
    <div class="stack-wide">
      <form class="row-tight wrap" @submit.prevent="read(key)">
        <input type="search" v-model.trim="key" placeholder="输入家庭组编号" aria-label="家庭组编号" required class="grow" autofocus>
        <button class="btn" :disabled="working">查询</button>
        <button type="button" class="btn-primary" @click="open('create')"><Plus :size="16"/>新建家庭组</button>
      </form>
      <div class="row-wide wrap" v-if="recents.length">
        <span class="gloss">最近查看</span>
        <button v-for="r in recents" :key="r.id" class="btn-link" @click="read(r.id)">{{ r.title }}</button>
      </div>
      <template v-if="group">
        <header class="row-between wrap">
          <div class="stack-tight">
            <div class="row-tight"><h2>{{ group.title }}</h2><DocRef :code="group.id" label="家庭组编号"/></div>
            <p class="gloss">{{ group.shared?'共享积分 '+numeric(group.available)+' 分':'未启用积分共享' }}　{{ group.note }}</p>
          </div>
          <div class="actions">
            <button class="btn" @click="open('join')"><UserPlus :size="15"/>添加成员</button>
            <button v-if="group.shared&&active.length>1" class="btn-primary" @click="open('share')"><ArrowLeftRight :size="15"/>积分转赠</button>
          </div>
        </header>
        <div class="grid-wrap line">
          <table class="grid-table">
            <thead><tr><th>成员</th><th>关系</th><th class="num">积分</th><th class="num">月转赠上限</th><th>状态</th><th>操作</th></tr></thead>
            <tbody>
              <tr v-for="m in group.members" :key="m.member_id">
                <td>
                  <div class="row-tight weight nowrap">{{ m.name }}<Crown v-if="m.member_id===group.owner_id" class="accent" aria-label="组主" :size="15"/></div>
                  <span class="aux mono">{{ m.member_id }}</span>
                </td>
                <td>{{ m.relation }}<span class="aux">{{ shortDate(m.joined) }} 加入</span></td>
                <td class="num">{{ numeric(m.points) }}</td>
                <td class="num">{{ allowance(m.allowance) }}</td>
                <td><StateTag :terms="memberStatus" :value="m.status"/></td>
                <td><div v-if="m.member_id!==group.owner_id" class="row-buttons">
                  <button v-if="m.status==='active'" class="btn-link" @click="open('owner',m)">设为组主</button>
                  <button class="btn-link danger" @click="open('leave',m)">移出</button>
                </div><span v-else class="gloss">组主</span></td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
      <div v-else class="empty-state">
        <h3>按家庭组编号查询</h3>
        <p>可在登记联或成员的入组记录中找到编号。</p>
      </div>
    </div>
    <template #actions>
      <button v-if="group" class="btn" @click="print"><Printer :size="15"/>打印登记联</button>
      <button class="btn" @click="$emit('close')">关闭</button>
    </template>
  </Modal>
  <Modal v-if="action==='create'||action==='join'" :title="state(action)" :subtitle="action==='join'?group?.title:shop.name"
    :submit="action==='create'?'创建家庭组':'确认加入'" :disabled="!account" :error="reason" :pending="working"
    @submit="submit" @close="open('')">
    <div class="stack">
      <div class="field">
        <span class="required">{{ action==='create'?'组主会籍':'添加会籍' }}</span>
        <MemberLookup v-model="account" autofocus/>
      </div>
      <template v-if="action==='create'">
        <label class="field"><span class="required">家庭名称</span><input v-model.trim="name" required></label>
        <label class="option"><input type="checkbox" v-model="shared">启用成员间积分转赠</label>
        <label class="field">备注<textarea v-model="note" rows="2"/></label>
      </template>
      <div class="form-grid" v-else>
        <label class="field">与组主关系<input v-model.trim="relation" required></label>
        <label class="field" v-if="group?.shared">月转赠上限
          <input v-model.number="limit" type="number" min="0" placeholder="留空不限，0 禁止转出">
        </label>
      </div>
    </div>
  </Modal>
  <Modal v-if="action==='share'" title="积分转赠" submit="确认转赠" :subtitle="group?.title" :pending="working" :error="reason"
    :disabled="!available||!target||!amount" @close="open('')" @submit="submit">
    <div class="stack">
      <label class="field">转出会员
        <select v-model="source" @change="target='';amount=''">
          <option v-for="m in active" :value="m.member_id" :key="m.member_id">{{ m.name }} · {{ m.member_id }} · {{ m.points }} 分</option>
        </select>
      </label>
      <label class="field">接收会员
        <select v-model="target" required>
          <option value="">请选择接收人</option>
          <option v-for="m in active.filter(r=>r.member_id!==source)" :key="m.member_id" :value="m.member_id">{{ m.name }} · {{ m.member_id }}</option>
        </select>
      </label>
      <label class="field">转赠积分<input type="number" v-model.number="amount" min="1" :max="available" required>
        <span class="gloss">本次最多可转 {{ numeric(available) }} 分</span>
      </label>
    </div>
  </Modal>
  <Ask v-if="action==='leave'||action==='owner'" :title="state(action)" :subtitle="group?.title" :submit="action==='leave'?'移出成员':'确认移交'"
    :operation="()=>change({member_id:selected!.member_id})" :danger="action==='leave'" @close="open('')">
    <p>{{ action==='leave'?'从家庭组移出':'将组主身份移交给' }} {{ selected?.name }}（{{ selected?.member_id }}）？</p>
    <p class="gloss">成员已持有的积分不会变动。</p>
  </Ask>
</template>
