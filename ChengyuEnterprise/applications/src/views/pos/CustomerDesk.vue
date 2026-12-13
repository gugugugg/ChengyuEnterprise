<script setup lang="ts">
import { ref } from 'vue'
import { ChevronRight,Contact,UserPlus } from 'lucide-vue-next'
import { type Member,identify } from '@/core/club'
import type { Customer } from './basket'
import { useList } from '@/core/lists'
import { storeQuery } from '@/core/catalog'
import { money,numeric } from '@/core/format'
import { useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import SearchInput from '@/shared/SearchInput.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Pager from '@/shared/Pager.vue'
import MemberEdit from '../club/MemberEdit.vue'
import ProfilePanel from '../club/ProfilePanel.vue'

defineProps<{member?:Customer}>()
const emit=defineEmits<{close:[];changed:[];choose:[person:Member]}>()
const registering=ref(false)
const chosen=ref('')
const {working,reason,perform}=useAction()
const feed=useList<Member>('members',()=>({...storeQuery(),status:'active'}),{size:8})
const {search,q,items,loading,error,total,page,size,refresh}=feed
function accept() {
  feed.find()
  if(!q.value) return
  if(!/\d/.test(q.value)) {
    if(items.value.length===1&&items.value[0].name===q.value) return emit('choose',items.value[0])
    return
  }
  perform(async()=>{
    const who=await identify(q.value)
    if(who.status==='active') emit('choose',who)
    else chosen.value=who.id
  },true)
}
function updated() {
  refresh()
  emit('changed')
}
</script>

<template>
  <Modal title="会员服务" :subtitle="member?'本单 · '+member.name:undefined" :error="reason" @close="emit('close')">
    <template #extra><button class="btn" @click="registering=true"><UserPlus :size="15"/>快速入会</button></template>
    <div class="stack">
      <button v-if="member" class="current" @click="chosen=member.id">
        <Contact :size="24"/>
        <div class="grow left"><strong>{{ member.name }} · {{ member.tier }}</strong>
          <p>{{ member.phone }}　{{ numeric(member.points) }} 积分　余额 {{ money(member.balance,member.currency,true) }}</p>
        </div>
        查看档案 <ChevronRight :size="17"/>
      </button>
      <div class="row-tight">
        <SearchInput class="grow" autofocus v-model="search" placeholder="会员姓名、编号、卡号或手机号" @submit="accept"/>
        <button class="btn-primary" :disabled="!search.trim()||working" @click="accept">识别</button>
      </div>
      <template v-if="q">
        <AsyncState :error="error" :loading="loading" :empty="!items.length" label="无匹配会员" @retry="refresh">
          <div class="people">
            <div class="person" v-for="r in items" :key="r.id">
              <button class="grow left" @click="chosen=r.id"><strong>{{ r.name }}</strong>　{{ r.tier }}
                <p class="subtle">{{ r.phone }}　·　{{ r.id }}</p>
              </button>
              <span class="gloss hide-mobile">{{ numeric(r.points) }} 积分</span>
              <button class="btn" @click="emit('choose',r)">用于本单</button>
            </div>
          </div>
          <Pager v-if="total>size" v-model="page" v-model:size="size" :total="total"/>
        </AsyncState>
      </template>
      <p class="subtle" v-else>扫描会员卡或输入完整号码后回车，也可按姓名和手机尾号选择。</p>
    </div>
    <MemberEdit v-if="registering" :phone="/^\d+$/.test(search)?search:undefined" @close="registering=false" @saved="emit('choose',$event)"/>
    <ProfilePanel v-if="chosen" :key="chosen" :id="chosen" for-sale @changed="updated" @close="chosen=''" @open="chosen=$event" @choose="emit('choose',$event)"/>
  </Modal>
</template>

<style scoped>
.current,.person { display:flex; align-items:center; gap:14px; padding:12px 0 }
.current { padding:17px; border:1px solid #c1e0d8; border-radius:var(--radius); background:var(--mist); color:var(--port) }
.person p,.current p { margin-top:3px; font-size:13px }
.person { border-block-start:1px solid var(--rule) }
.person button:first-child:hover strong { color:var(--sea) }
</style>
