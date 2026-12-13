<script setup lang="ts">
import { ref,shallowRef } from 'vue'
import { ArrowLeft,Plus,TicketPlus } from 'lucide-vue-next'
import { doc,get,post } from '@/core/rpc'
import { type Audience,type Launch,type LaunchResult,type Campaign,activityName,brief,face } from '@/core/marketing'
import { type Member } from '@/core/club'
import { useList } from '@/core/lists'
import { useAction,notify } from '@/core/notices'
import { storeForm,storeQuery } from '@/core/catalog'
import { shop,currency,storeName } from '@/core/station'
import { stamp,money,numeric,percent } from '@/core/format'
import { saveSheet } from '@/core/export'
import Modal from '@/shared/Modal.vue'
import RecordSet from '@/shared/RecordSet.vue'
import DocRef from '@/shared/DocRef.vue'
import Lookup from '@/shared/Lookup.vue'
import SegmentForm from './SegmentForm.vue'

interface Delivery {
  id:string
  sent:string[]
  skipped:{member:string;reason:string}[]
}
defineEmits<{close:[]}>()
const current=shallowRef<Audience>()
const campaign=shallowRef<Campaign>()
const view=ref('list')
const dialog=ref('')
const volume=ref<number|''>('')
const scheduled=ref(false)
const result=shallowRef<Delivery>()
const detail=shallowRef<LaunchResult>()
const {working,reason,perform}=useAction()
const groups=useList<Audience>('segments',storeQuery,{size:10})
const members=useList<Member>(()=>doc('segments',current.value?.id||'','members'),storeQuery,{
  size:10,enabled:()=>!!current.value,
})
const log=useList<Launch>(()=>doc('segments',current.value?.id||'','history'),storeQuery,{
  size:10,enabled:()=>!!current.value&&view.value==='history',
})
function show(a:Audience) {
  current.value=a
  view.value='members'
  dialog.value=''
}
function create(a:Audience) {
  groups.refresh()
  show(a)
}
function launch() {
  scheduled.value=false
  campaign.value=undefined
  volume.value=reason.value=''
  dialog.value='launch'
}
function submit() {
  perform(async()=>{
    const order=await post<Delivery>(doc('segments',current.value!.id,'coupons'),{
      ...storeForm(),promotion_id:campaign.value!.id,limit:volume.value||undefined,
    })
    result.value=order
    dialog.value='result'
    view.value='history'
    log.refresh()
    members.refresh()
    notify('投放已完成',order.id)
  },true)
}
function review(row:Launch) {
  perform(async()=>{
    detail.value=await get<LaunchResult>(doc('segments/history',row.id),storeQuery())
    dialog.value='review'
  },true)
}
function save(r:Delivery) {
  saveSheet('定向发券_'+r.id,['状态','券号','跳过会员','原因'],[
    ...r.sent.map(s=>['发放成功',s]),
    ...r.skipped.map(m=>['跳过','',m.member,m.reason]),
  ])
}
</script>

<template>
  <Modal title="客群投放" size="lg" :subtitle="shop.name" :error="!dialog?reason:''" @close="$emit('close')">
    <div class="stack">
      <template v-if="current">
        <div class="row-between wrap">
          <button class="btn-link" @click="current=undefined;view='list'"><ArrowLeft :size="16"/>客群列表</button>
          <DocRef :code="current.id" label="客群编号"/>
        </div>
        <div>
          <h2>{{ current.title }} · {{ numeric(members.total.value) }} 人</h2>
          <p class="gloss">{{ current.description||'按会籍条件实时匹配' }}</p>
        </div>
        <div class="tabs compact">
          <button :aria-pressed="view==='members'" @click="view='members'">匹配会员</button>
          <button :aria-pressed="view==='history'" @click="view='history'">投放记录</button>
        </div>
        <div class="surface" v-if="view==='members'">
          <RecordSet :source="members" compact v-slot="{items}" label="当前没有符合条件的会籍">
            <table class="grid-table">
              <thead><tr><th>会员</th><th>登记门店</th><th>会籍等级</th><th class="num">积分</th><th class="num">储值余额</th></tr></thead>
              <tbody><tr v-for="r in items" :key="r.id">
                <td><strong>{{ r.name }}</strong><span class="aux mono">{{ r.id }}</span></td>
                <td>{{ storeName(r.store_id) }}</td><td>{{ r.tier }}</td><td class="num">{{ numeric(r.points) }}</td><td class="num">{{ money(r.balance,r.currency,true) }}</td>
              </tr></tbody>
            </table>
          </RecordSet>
        </div>
        <div class="surface" v-else>
          <RecordSet :source="log" compact v-slot="{items}" label="该客群暂无投放记录">
            <table class="grid-table">
              <thead><tr><th>投放批次</th><th>活动</th><th class="num">成功</th><th class="num">跳过</th><th>核销</th></tr></thead>
              <tbody><tr v-for="r in items" :key="r.id">
                <td><DocRef :code="r.id"/><span class="aux">{{ stamp(r.started_at) }}</span></td>
                <td>{{ r.promo_title }}<span class="aux mono">{{ r.campaign_id }}</span></td>
                <td class="num">{{ numeric(r.sent) }}</td><td class="num">{{ numeric(r.skipped) }}</td>
                <td><button class="btn-link" @click="review(r)">查看效果</button></td>
              </tr></tbody>
            </table>
          </RecordSet>
        </div>
      </template>
      <template v-else>
        <p class="gloss">投放时重新匹配全部有效会籍。可按会员等级、累计消费、生日月和常用门店等条件筛选。</p>
        <div class="surface">
          <RecordSet :source="groups" compact v-slot="{items}" label="还没有保存的客群">
            <table class="grid-table">
              <thead><tr><th>客群</th><th>说明</th><th>创建人</th><th>创建时间</th><th>操作</th></tr></thead>
              <tbody><tr v-for="a in items" :key="a.id" class="clickable" @click="show(a)">
                <td><strong>{{ a.title }}</strong><span class="aux mono">{{ a.id }}</span></td>
                <td>{{ a.description||'—' }}</td><td>{{ a.owner }}</td><td class="timestamp">{{ stamp(a.created_at) }}</td>
                <td><button class="btn-link">查看客群</button></td>
              </tr></tbody>
            </table>
          </RecordSet>
        </div>
      </template>
    </div>
    <template #actions>
      <button class="btn" @click="$emit('close')">关闭</button>
      <button v-if="current" class="btn-primary" :disabled="!members.total.value" @click="launch"><TicketPlus :size="16"/>定向发券</button>
      <button v-else class="btn-primary" @click="dialog='create'"><Plus :size="16"/>新建客群</button>
    </template>
  </Modal>
  <SegmentForm v-if="dialog==='create'" @close="dialog=''" @saved="create"/>
  <Modal v-if="dialog==='launch'" title="定向发券" :subtitle="current?.title" submit="确认发券"
    :disabled="!campaign" :pending="working" :error="reason" @submit="submit" @close="dialog=''">
    <div class="stack">
      <div class="field">
        <span class="required">投放活动</span>
        <Lookup v-model="campaign" path="promotions" :filters="{...storeQuery(),status:scheduled?'scheduled':'active',kind:'coupon'}"
          placeholder="输入券活动名称或编号" :name="activityName" :detail="face" :right="brief"/>
        <label class="option"><input type="checkbox" v-model="scheduled" @change="campaign=undefined">预发即将开始的优惠券</label>
      </div>
      <label class="field">本次投放人数上限
        <input type="number" min="1" v-model.number="volume" :placeholder="'全部 '+members.total.value+' 人'">
      </label>
      <p class="notch">按会员编号顺序处理，最多触达 {{ numeric(Math.min(volume||Infinity,members.total.value)) }} 位会员。达领取上限、等级不符等情况将列入跳过清单。</p>
    </div>
  </Modal>
  <Modal v-if="dialog==='result'&&result" title="发券结果" :subtitle="result.id" @close="dialog=''">
    <div class="stack">
      <h3>成功发放 {{ numeric(result.sent.length) }} 张，跳过 {{ numeric(result.skipped.length) }} 人</h3>
      <div class="row-between" v-for="s in result.skipped.slice(0,10)" :key="s.member">
        <span class="mono">{{ s.member }}</span><span>{{ s.reason }}</span>
      </div>
      <p v-if="result.skipped.length>10" class="gloss">完整名单可导出查看。</p>
    </div>
    <template #actions>
      <button class="btn" @click="dialog=''">关闭</button>
      <button class="btn-primary" @click="save(result)">导出发券结果</button>
    </template>
  </Modal>
  <Modal v-if="dialog==='review'&&detail" :title="detail.promo_title" :subtitle="detail.id" @close="dialog=''">
    <dl class="detail-grid">
      <div><dt>发券数</dt><dd>{{ numeric(detail.sent) }}</dd></div>
      <div><dt>已核销</dt><dd>{{ numeric(detail.used) }}</dd></div>
      <div><dt>核销率</dt><dd>{{ percent(detail.use_bp) }}</dd></div>
      <div><dt>销售额</dt><dd>{{ money(detail.sales,currency,true) }}</dd></div>
      <div><dt>退款额</dt><dd>{{ money(detail.refunds,currency,true) }}</dd></div>
      <div><dt>净销售额</dt><dd>{{ money(detail.sales-detail.refunds,currency,true) }}</dd></div>
    </dl>
  </Modal>
</template>
