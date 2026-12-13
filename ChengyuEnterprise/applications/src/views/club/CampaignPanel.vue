<script setup lang="ts">
import { computed,ref } from 'vue'
import { Copy,TicketPlus } from 'lucide-vue-next'
import { doc,post } from '@/core/rpc'
import { storeForm,storeQuery } from '@/core/catalog'
import { type CampaignDetail,type Qualifier,type Performance,stages,brief,scope,schedule,couponValid,relations } from '@/core/marketing'
import { currency,storeName } from '@/core/station'
import { amountStep,fromMinor,money,numeric,percent,qty,stamp,toMinor,ratio } from '@/core/format'
import { useRead } from '@/core/lists'
import { notify,useAction } from '@/core/notices'
import DocRef from '@/shared/DocRef.vue'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import Ask from '@/shared/Ask.vue'
import CampaignCoverage from './CampaignCoverage.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{close:[];copy:[value:CampaignDetail];issue:[value:CampaignDetail];changed:[]}>()
const {data:r,error,loading,refresh}=useRead<CampaignDetail>(doc('promotions',props.id),storeQuery)
const tab=ref('base')
const {data:stats,loading:reloading,error:failure,refresh:reload}=useRead<Performance>(
  doc('promotions',props.id,'usage'),storeQuery,()=>tab.value==='usage')
const action=ref('')
const budget=ref('')
const ends=ref('')
const shops=ref<string[]>([])
const products=ref<Qualifier[]>([])
const stateLabel=computed(()=>r.value?.status==='paused'?'重新启用':'暂停活动')
const captions:Record<string,string>={extend:'调整截止日',scope:'变更清单',budget:'调整活动预算'}
const {perform,reason,working}=useAction()
function open(key:string) {
  if (!r.value) return
  reason.value=''
  ends.value=r.value.ends
  budget.value=r.value.budget!==null?fromMinor(r.value.budget,currency.value):''
  shops.value=r.value.stores.slice()
  products.value=r.value.products.map(p=>({...p}))
  action.value=key
}
async function submit(values:object) {
  const result=await post<CampaignDetail>(doc('promotions',props.id,action.value),{...storeForm(),...values})
  r.value=result
  action.value=''
  notify('活动已更新',props.id)
  if (tab.value==='usage') reload()
  emit('changed')
}
function status(note:string) {
  return submit({status:r.value!.status==='paused'?'active':'paused',reason:note})
}
function save() {
  perform(async()=>{
    if (action.value==='extend') await submit({ends:ends.value})
    else if (action.value==='budget') await submit({budget:toMinor(budget.value,currency.value)})
    else await submit({products:products.value,stores:shops.value})
  },true)
}
defineExpose({refresh:()=>{refresh();if(tab.value==='usage')reload()}})
</script>

<template>
  <Modal drawer size="lg" :title="r?.name||'活动详情'" :subtitle="id" @close="emit('close')">
    <AsyncState :error="error" :loading="loading&&!r" @retry="refresh">
      <div v-if="r" class="stack-wide">
        <div class="row-between wrap">
          <div class="row-tight"><StateTag :value="r.status" :terms="stages"/><strong>{{ r.type_name }}</strong></div>
          <DocRef :code="r.id" label="活动编号"/>
        </div>
        <section class="banner">
          <div>
            <h2>{{ brief(r) }}</h2>
            <p>{{ r.starts }} 至 {{ r.ends }}　{{ schedule(r) }}</p>
          </div>
          <div v-if="r.kind==='coupon'">
            <h2>{{ numeric(r.issued) }} / {{ r.quota??'不限' }}</h2>
            <p>已发券 / 总量</p>
          </div>
        </section>
        <div class="tabs compact">
          <button :aria-pressed="tab==='base'" @click="tab='base'">活动规则</button>
          <button :aria-pressed="tab==='usage'" @click="tab='usage'">投入与核销</button>
          <button :aria-pressed="tab==='log'" @click="tab='log'">变更记录</button>
        </div>
        <template v-if="tab==='base'">
          <dl class="detail-grid three">
            <div><dt>主办门店</dt><dd>{{ scope(r) }}</dd></div>
            <div><dt>适用等级</dt><dd>{{ r.tier||'全部' }}</dd></div>
            <div><dt>适用分类</dt><dd>{{ r.category||'全部' }}</dd></div>
            <div><dt>优先级</dt><dd>{{ r.priority }}</dd></div>
            <div><dt>促销组合</dt><dd>{{ r.stackable?'可叠加':'独享' }}</dd></div>
            <div><dt>每人上限</dt><dd>{{ r.max_per_member??'不限' }}</dd></div>
            <div><dt>单笔优惠上限</dt><dd>{{ r.rule.cap?money(r.rule.cap,currency,true):'不限' }}</dd></div>
            <div><dt>活动预算</dt><dd>{{ r.budget===null?'不限':money(r.budget,currency,true) }}</dd></div>
            <div><dt>发布人</dt><dd>{{ r.created_by }}</dd></div>
            <div v-if="r.sku"><dt>单品货号</dt><dd>{{ r.sku }}</dd></div>
            <template v-if="r.kind==='coupon'">
              <div><dt>领券后有效天数</dt><dd>{{ r.rule.valid_days??'至活动结束' }}</dd></div>
              <div><dt>转赠</dt><dd>{{ r.rule.transferable?'允许':'不可转赠' }}</dd></div>
            </template>
            <div v-if="r.stores.length" class="span-all"><dt>其他参与门店</dt><dd>{{ r.stores.map(storeName).join('、') }}</dd></div>
            <div v-if="r.remark" class="span-all"><dt>内部备注</dt><dd>{{ r.remark }}</dd></div>
          </dl>
          <div class="row-tight wrap">
            <button class="btn" @click="open('extend')">调整截止日</button>
            <button class="btn" @click="open('budget')">调整预算</button>
            <button class="btn" @click="open('scope')">变更清单</button>
          </div>
          <div class="grid-wrap line" v-if="r.rule.levels?.length">
            <table class="grid-table">
              <thead><tr><th>阶梯</th><th class="num">消费满</th><th class="num">立减</th><th class="num">减免比例</th></tr></thead>
              <tbody><tr v-for="(level,i) in r.rule.levels" :key="i">
                <td>{{ i+1 }}</td><td class="num">{{ money(level.min,currency) }}</td>
                <td class="num">{{ money(level.amount,currency) }}</td><td class="num">{{ percent(level.rate_bp||0) }}</td>
              </tr></tbody>
            </table>
          </div>
          <div class="grid-wrap line" v-if="r.products.length">
            <table class="grid-table">
              <thead><tr><th>商品清单</th><th>货号</th><th>适用关系</th><th class="num">最低数量</th></tr></thead>
              <tbody><tr v-for="p in r.products" :key="p.sku">
                <td>{{ p.name }}</td><td class="mono">{{ p.sku }}</td><td>{{ relations[p.relation] }}</td>
                <td class="num">{{ p.relation==='required'?qty(p.qty_milli):'—' }}</td>
              </tr></tbody>
            </table>
          </div>
        </template>
        <AsyncState v-else-if="tab==='usage'" :loading="reloading" :error="failure" @retry="reload">
          <template v-if="stats">
            <dl class="ribbon">
              <div><dt>成交笔数</dt><dd>{{ numeric(stats.performance.orders) }}</dd></div>
              <div><dt>消费会员数</dt><dd>{{ numeric(stats.performance.members) }}</dd></div>
              <div><dt>优惠总额</dt><dd>{{ money(stats.performance.gross,currency) }}</dd></div>
              <div><dt>退款冲回</dt><dd>{{ money(stats.performance.returns,currency) }}</dd></div>
            </dl>
            <div class="notch row-between">
              <span>实际投入 {{ money(stats.spent,currency,true) }}</span>
              <strong v-if="stats.budget">占预算 {{ ratio(stats.spent,stats.budget) }}%</strong>
            </div>
            <div class="row-wide" v-if="stats.coupons.length">
              <span v-for="c in stats.coupons" :key="c.status" class="row-tight">
                <StateTag :value="c.status"/>{{ numeric(c.quantity) }} 张
              </span>
            </div>
            <div v-if="stats.by_store.length" class="grid-wrap line">
              <table class="grid-table">
                <thead><tr><th>参与门店</th><th class="num">销售笔数</th><th class="num">净投入</th></tr></thead>
                <tbody><tr v-for="s in stats.by_store" :key="s.store_id">
                  <td>{{ storeName(s.store_id) }}</td><td class="num">{{ numeric(s.tickets) }}</td><td class="num">{{ money(s.amount,currency) }}</td>
                </tr></tbody>
              </table>
            </div>
          </template>
        </AsyncState>
        <div v-else class="stack">
          <div v-for="e in r.history" :key="e.id" class="row-between">
            <div><strong>{{ e.note }}</strong><p class="gloss" v-if="e.new_state">{{ e.old_state||'—' }} → {{ e.new_state }}</p></div>
            <span class="subtle">{{ e.operator }} · {{ stamp(e.created_at) }}</span>
          </div>
        </div>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="r">
        <button v-if="r.status!=='expired'" class="btn-link" :class="{danger:r.status!=='paused'}" @click="open('status')">{{ stateLabel }}</button>
        <span class="grow"/>
        <button class="btn" @click="emit('copy',r)"><Copy :size="15"/>沿用创建</button>
        <button class="btn-primary" v-if="couponValid(r)" @click="emit('issue',r)"><TicketPlus :size="16"/>发放优惠券</button>
        <button class="btn" @click="emit('close')">关闭</button>
      </template>
    </template>
  </Modal>
  <Ask v-if="action==='status'" :title="stateLabel" :submit="stateLabel" :subtitle="r?.name"
    :danger="r?.status!=='paused'" :operation="status" memo="调整原因" @close="action=''">
    <p>变更会同步到所有参与门店，已经结算的小票不受影响。</p>
  </Ask>
  <Modal v-else-if="action" :title="captions[action]" :subtitle="r?.name" :size="action==='scope'?'lg':'md'"
    submit="保存变更" :error="reason" :pending="working" @submit="save" @close="action=''">
    <label class="field" v-if="action==='budget'">总预算 · {{ currency }}
      <input v-model="budget" type="number" :step="amountStep(currency)" :min="fromMinor(r!.spent,currency)" required>
      <small>已投入 {{ money(r!.spent,currency,true) }}</small>
    </label>
    <label class="field" v-else-if="action==='extend'">截止日期
      <input type="date" v-model="ends" :min="r?.starts" required>
      <small>截止日当天仍可参加活动。</small>
    </label>
    <CampaignCoverage v-else v-model="products" v-model:shops="shops" :base="r?.store_id" :all="!r?.store_id"/>
  </Modal>
</template>

<style scoped>
.banner { display:flex; justify-content:space-between; align-items:start; gap:18px; flex-wrap:wrap; padding:19px; border-radius:9px; background:#163f4e }
.banner h2 { color:white; font-size:20px }
.banner p { color:#c4e3e6; margin-top:6px; font-size:13px }
</style>
