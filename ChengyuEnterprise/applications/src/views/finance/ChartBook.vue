<script setup lang="ts">
import { computed,ref,shallowRef } from 'vue'
import { Plus } from 'lucide-vue-next'
import { useRead } from '@/core/lists'
import { useRows,contains } from '@/core/slice'
import { post,doc } from '@/core/rpc'
import { type Account,accountName,sides } from '@/core/finance'
import { useAction,notify } from '@/core/notices'
import { storeForm } from '@/core/catalog'
import Modal from '@/shared/Modal.vue'
import Pager from '@/shared/Pager.vue'
import Ask from '@/shared/Ask.vue'
import SearchInput from '@/shared/SearchInput.vue'
import AsyncState from '@/shared/AsyncState.vue'

const emit=defineEmits<{close:[];changed:[];focus:[code:string]}>()
const {data:chart,loading,error,refresh}=useRead<Account[]>('finance/accounts')
const groups=computed(()=>Array.from(new Set(chart.value?.map(r=>r.group_name))))
const q=ref('')
const group=ref('')
const active=ref(false)
const target=shallowRef<Account>()
const action=ref('')
const code=ref('')
const name=ref('')
const {working,perform,reason}=useAction()
const {page,size,count,portion}=useRows(()=>(chart.value||[]).filter(r=>(
  (!active.value||r.enabled)&&(!group.value||r.group_name===group.value)&&contains(q.value,r.code,r.title)
)),12)
function open(row:Account,key:string) {
  action.value=key
  target.value=row
  reason.value=name.value=''
  code.value=row.code
}
function complete() {
  action.value=''
  emit('changed')
  refresh()
}
async function toggle() {
  await post(doc('finance/accounts',target.value!.code,'status'),{...storeForm(),enabled:!target.value!.enabled})
  complete()
}
function create() {
  perform(async()=>{
    const result=await post<Account>('finance/accounts',{...storeForm(),parent:target.value!.code,code:code.value,title:name.value})
    q.value=result.code
    group.value=''
    page.value=1
    notify('已增加明细科目',accountName(result))
    complete()
  },true)
}
</script>

<template>
  <Modal title="核算科目表" subtitle="集团共用" size="lg" @close="emit('close')">
    <div class="stack">
      <div class="row-tight wrap">
        <SearchInput v-model="q" placeholder="科目号或名称" @submit="page=1"/>
        <select v-model="group" aria-label="科目类别" @change="page=1">
          <option value="">全部类别</option><option v-for="g in groups" :key="g">{{ g }}</option>
        </select>
        <label class="option"><input type="checkbox" v-model="active">仅启用</label>
      </div>
      <AsyncState :loading="loading" :error="error" @retry="refresh" :empty="!count" label="没有匹配科目">
        <div class="grid-wrap line">
          <table class="grid-table">
            <thead><tr><th>编码</th><th>名称</th><th>类别</th><th>方向</th><th>状态</th><th>操作</th></tr></thead>
            <tbody><tr v-for="r in portion" :key="r.code">
              <td><button class="btn-link mono" @click="emit('focus',r.code)">{{ r.code }}</button></td>
              <td>{{ r.title }}<span class="aux" v-if="r.parent">上级 {{ r.parent }}</span></td>
              <td>{{ r.group_name }}</td><td>{{ sides[r.normal] }}</td><td>{{ r.enabled?'启用':'停用' }}</td>
              <td><div class="row-buttons">
                <button class="btn-link" @click="open(r,'create')"><Plus :size="14"/>明细科目</button>
                <button v-if="r.parent" class="btn-link" :class="{danger:r.enabled}" @click="open(r,'toggle')">{{ r.enabled?'停用':'启用' }}</button>
              </div></td>
            </tr></tbody>
          </table>
        </div>
      </AsyncState>
      <Pager v-model="page" v-model:size="size" :total="count" compact/>
    </div>
  </Modal>
  <Ask v-if="action==='toggle'" :title="target!.enabled?'停用科目':'启用科目'" :submit="target!.enabled?'停用':'启用'"
    :subtitle="accountName(target!)" :danger="!!target!.enabled" :operation="toggle" @close="action=''">
    <p>科目状态在集团各门店间共享，原有凭证不变。</p>
  </Ask>
  <Modal v-if="action==='create'" title="新增明细科目" :subtitle="'上级　'+accountName(target!)" submit="保存科目"
    :pending="working" :error="reason" @submit="create" @close="action=''">
    <div class="stack">
      <label class="field">编码<input v-model.trim="code" required autofocus inputmode="numeric">
        <small>在上级编码后附加顺序数字</small></label>
      <label class="field">名称<input v-model.trim="name" required></label>
      <p class="gloss">{{ target!.group_name }}　·　余额方向为{{ sides[target!.normal] }}方</p>
    </div>
  </Modal>
</template>
