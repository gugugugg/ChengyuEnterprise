<script setup lang="ts">
import { computed,ref } from 'vue'
import { ChevronRight, Pencil, UserRoundCheck } from 'lucide-vue-next'
import { doc,post } from '@/core/rpc'
import { type Profile, memberStatus, tierNames } from '@/core/club'
import { storeQuery,storeForm } from '@/core/catalog'
import { money,numeric,shortDate } from '@/core/format'
import { workstation } from '@/core/station'
import { useRead } from '@/core/lists'
import { notify } from '@/core/notices'
import AsyncState from '@/shared/AsyncState.vue'
import Ask from '@/shared/Ask.vue'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'
import MemberEdit from './MemberEdit.vue'
import IdentityPanel from './IdentityPanel.vue'
import MoneyLog from './MoneyLog.vue'
import AccountForm from './AccountForm.vue'
import MemberCoupons from './MemberCoupons.vue'
import MemberInsights from './MemberInsights.vue'
import MergeMember from './MergeMember.vue'
import AwardShelf from './AwardShelf.vue'
import MemberChanges from './MemberChanges.vue'

const props=defineProps<{id:string;tab?:string;forSale?:boolean}>()
const emit=defineEmits<{close:[];changed:[];open:[id:string];choose:[person:Profile]}>()
const {data:person,loading,error,refresh}=useRead<Profile>(doc('members',props.id),storeQuery)
const tab=ref(props.tab || 'identity')
const action=ref('')
const version=ref(0)
const usable=computed(()=>person.value?.status==='active')
const tabs=[
  ['identity','资料与卡片'],['wallet','储值'],['points','积分'],['coupons','优惠券'],
  ['insights','消费记录'],['changes','变更记录'],
]
const tier=computed(()=>tierNames.indexOf(person.value?.tier||''))
function saved(data?:Profile) {
  action.value=''
  if (data) person.value=data
  else refresh()
  version.value++
  emit('changed')
}
async function status(memo:string) {
  const next=usable.value?'frozen':'active'
  const data=await post<Profile>(doc('members',props.id,'status'),{...storeForm(),status:next,reason:memo})
  notify(next==='active'?'会籍已恢复':'会籍已冻结')
  saved(data)
}
function merged(target:string) {
  emit('changed')
  emit('open',target)
}
</script>

<template>
  <Modal drawer size="xl" title="会员档案" :subtitle="id" @close="emit('close')">
    <AsyncState :error="error" :loading="loading && !person" @retry="refresh">
      <div class="stack-wide" v-if="person">
        <div class="row-between wrap">
          <div class="row wrap">
            <span class="avatar" :class="'tier-'+tier">{{ person.name.slice(0,1) }}</span>
            <div>
              <div class="row">
                <h2>{{ person.name }}</h2>
                <span class="level">{{ person.tier }}</span>
                <StateTag :value="person.status" :terms="memberStatus"/>
              </div>
              <span class="subtle">{{ person.phone }}　·　{{ shortDate(person.joined_at) }} 入会</span>
            </div>
          </div>
          <button v-if="usable" class="btn" @click="action='edit'"><Pencil :size="15"/>修改资料</button>
        </div>
        <p v-if="person.merged_into" class="notch">
          会籍已并入
          <button class="btn-link" @click="emit('open',person.merged_into)">{{ person.merged_into }}<ChevronRight :size="14"/></button>
        </p>
        <dl class="ribbon totals">
          <div><dt>积分</dt><dd>{{ numeric(person.points) }}</dd></div>
          <div><dt>储值余额 · {{ person.currency }}</dt><dd>{{ money(person.balance,person.currency) }}</dd></div>
          <div><dt>未使用优惠券</dt><dd>{{ person.coupon_count }}</dd></div>
          <div><dt>累计消费</dt><dd>{{ money(person.lifetime_spend,person.currency) }}</dd></div>
        </dl>
        <div class="tabs compact">
          <button v-for="[key,label] in tabs" :key="key" :aria-pressed="tab===key" @click="tab=key">{{ label }}</button>
        </div>
        <IdentityPanel v-if="tab==='identity'" :person="person" @changed="saved"/>
        <MoneyLog
          v-if="tab==='wallet'||tab==='points'" :key="tab+version" :person="person"
          :points="tab==='points'" @changed="saved()" @action="action=$event"
        />
        <MemberCoupons v-if="tab==='coupons'" :person="person" @changed="saved()"/>
        <MemberInsights v-if="tab==='insights'" :person="person"/>
        <MemberChanges v-if="tab==='changes'" :person="person" @open="emit('open',$event)"/>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="person">
        <template v-if="workstation.role==='hq' && person.status!=='merged'">
          <button class="btn-link" :class="{danger:usable}" @click="action='status'">{{ usable?'冻结会籍':'恢复会籍' }}</button>
          <button v-if="usable" class="btn-link" @click="action='merge'">合并会员</button>
        </template>
        <span class="grow"/>
        <template v-if="usable">
          <button class="btn" @click="action='redeem'">积分兑礼</button>
          <button class="btn" @click="action='topup'">储值充值</button>
          <button v-if="forSale" class="btn-primary" @click="emit('choose',person)"><UserRoundCheck :size="16"/>用于本单</button>
          <RouterLink v-else-if="workstation.role==='pos'" class="btn-primary" :to="{path:'/pos',query:{member:person.id}}">用于本单</RouterLink>
        </template>
        <button v-if="!forSale || !usable" class="btn" @click="emit('close')">关闭</button>
      </template>
    </template>
  </Modal>
  <template v-if="person">
    <MemberEdit v-if="action==='edit'" :person="person" @close="action=''" @saved="saved"/>
    <Ask v-if="action==='status'" :title="usable?'冻结会籍':'恢复会籍'" :danger="usable"
      :subtitle="person.id+' · '+person.name" memo="变更原因" submit="确认变更" :operation="status" @close="action=''">
      <p>{{ usable?'冻结后该会员将暂停使用会籍权益。':'恢复后该会员可继续使用会籍权益。' }}</p>
    </Ask>
    <MergeMember v-if="action==='merge'" :person="person" @close="action=''" @saved="merged"/>
    <AccountForm
      v-if="['topup','cashout','adjust'].includes(action)"
      :mode="action" :person="person" @close="action=''" @saved="saved()"
    />
    <AwardShelf v-if="action==='redeem'" :person="person" @close="action=''" @changed="refresh();emit('changed');version++"/>
  </template>
</template>

<style scoped>
.avatar {
  display: grid;
  place-items: center;
  width: 53px;
  height: 53px;
  border-radius: 50%;
  color: var(--sea);
  font-size: 21px;
  background: var(--foam);
}
.tier-1 { color: #476277; background: #e9eef4 }
.tier-2 { color: #90521e; background: #fff2d4 }
.tier-3 { color: var(--violet); background: var(--lilac) }
.level { color: var(--text); font-weight: var(--medium) }
.totals { background: var(--light); border-radius: 8px }
</style>
