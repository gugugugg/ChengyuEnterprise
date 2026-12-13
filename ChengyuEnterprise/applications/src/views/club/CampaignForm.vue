<script setup lang="ts">
import { computed,reactive,ref } from 'vue'
import { Plus,Trash2 } from 'lucide-vue-next'
import { post } from '@/core/rpc'
import { useRead } from '@/core/lists'
import { amountStep,fromMinor,milli,qty,shiftDays,toMinor } from '@/core/format'
import { type CampaignDetail,type EntryRule,type Qualifier,mechanisms,week } from '@/core/marketing'
import { tierNames } from '@/core/club'
import { storeForm,storeQuery } from '@/core/catalog'
import { currency,shop,today } from '@/core/station'
import { notify,useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import CampaignCoverage from './CampaignCoverage.vue'

const {source}=defineProps<{source?:CampaignDetail}>()
const emit=defineEmits<{close:[];saved:[campaign:CampaignDetail]}>()
const {data:categories}=useRead<string[]>('categories',storeQuery)
const {perform,reason,working}=useAction()
const step=amountStep(currency.value)
const display=(n?:number|null)=>n==null?'':fromMinor(n,currency.value)
const minor=(n:string|number)=>toMinor(n,currency.value)
const base=reactive({
  name:source?source.name+' · 新期':'',
  kind:source?.kind||'minus',
  starts:today.value,
  ends:shiftDays(today.value,30),
  days:source?.days.slice()||[],
  clock_from:source?.clock_from||'',
  clock_to:source?.clock_to||'',
  category:source?.category||'',
  sku:source?.sku||'',
  tier:source?.tier||'',
  priority:source?.priority||0,
  stackable:source?.stackable||false,
  remark:source?.remark||'',
  all_stores:source?.store_id===null,
})
const shops=ref<string[]>(source?.stores.slice()||[])
const products=ref<Qualifier[]>(source?.products.map(line=>({
  ...line,qty_milli:Math.max(1,Math.round(line.qty_milli/1000))*1000,
}))||[])
const threshold=ref(display(source?.threshold))
const amount=ref(display(source?.amount))
const points=ref(source?.kind==='points'?source.amount:100)
const discount=ref((source?.rate_bp||1000)/100)
const budget=ref(display(source?.budget))
const quota=ref<number|''>(source?.quota??'')
const limit=ref<number|''>(source?.max_per_member??'')
const cap=ref(display(source?.rule.cap))
const days=ref<number|''>(source?.rule.valid_days??'')
const repeat=ref(!!source?.rule.repeat)
const transfer=ref(!!source?.rule.transferable)
const pack=ref((source?.rule.pack_milli||3000)/1000)
const levels=ref(source?.rule.levels?.map(row=>({
  min:display(row.min),amount:display(row.amount),rate:row.rate_bp/100||0,
}))||[{min:'',amount:'',rate:0}])
const paused=ref(false)
const rate=computed(()=>['pair','rate'].includes(base.kind))
const fixed=computed(()=>!rate.value&&!['points','ladder'].includes(base.kind))
const guarded=computed(()=>rate.value||base.kind==='ladder'||base.kind==='bundle'||(base.kind==='minus'&&repeat.value))
function prepareRule() {
  const r:EntryRule={}
  if (base.kind==='coupon') {
    if (days.value) r.valid_days=days.value
    r.transferable=transfer.value
  }
  if (base.kind==='minus') r.repeat=repeat.value
  if (guarded.value&&cap.value) r.cap=minor(cap.value)
  if (base.kind==='bundle') r.pack_milli=milli(pack.value)
  if (base.kind==='ladder') {
    r.levels=levels.value.map(row=>({min:minor(row.min),amount:minor(row.amount),rate_bp:Math.round(row.rate*100)}))
      .sort((a,b)=>a.min-b.min)
  }
  return r
}
function save() {
  perform(async()=>{
    const campaign=await post<CampaignDetail>('promotions',{
      ...storeForm(),...base,
      name:base.name.trim(),clock_from:base.clock_from||null,clock_to:base.clock_to||null,
      status:paused.value?'paused':'active',
      amount:base.kind==='points'?points.value:fixed.value?minor(amount.value):0,
      rate_bp:rate.value?Math.round(discount.value*100):0,
      threshold:base.kind==='ladder'?0:minor(threshold.value),
      quota:base.kind==='coupon'?quota.value||null:null,max_per_member:limit.value||null,
      budget:budget.value!==''?minor(budget.value):null,rule:prepareRule(),
      products:products.value,stores:base.all_stores?[]:shops.value,
    })
    notify('活动已发布',campaign.id)
    emit('saved',campaign)
  },true)
}
</script>

<template>
  <Modal :title="source?'沿用活动创建新一期':'新建活动'" :subtitle="shop.name+' · '+currency" size="lg"
    :submit="paused?'保存并暂停':'发布活动'" :error="reason" :pending="working" :disabled="!base.name.trim()"
    @submit="save" @close="emit('close')">
    <div class="stack-wide">
      <div class="form-grid">
        <label class="field"><span class="required">活动名称</span><input v-model="base.name" required autofocus placeholder="顾客可见的活动名称"></label>
        <label class="field">活动类型
          <select v-model="base.kind"><option v-for="(name,k) in mechanisms" :value="k" :key="k">{{ name }}</option></select>
        </label>
        <label class="field">开始日期<input type="date" v-model="base.starts" required></label>
        <label class="field">结束日期<input type="date" v-model="base.ends" :min="base.starts" required></label>
      </div>
      <div class="form-grid controls">
        <label v-if="base.kind!=='ladder'" class="field">消费门槛
          <input v-model="threshold" type="number" :step="step" :min="repeat&&base.kind==='minus'?step:0" :required="repeat&&base.kind==='minus'" placeholder="无门槛">
        </label>
        <label v-if="fixed" class="field">
          <span class="required">{{ base.kind==='price'?'专享单价':base.kind==='coupon'?'优惠券面额':'立减金额' }}</span>
          <input v-model="amount" type="number" :step="step" :min="step" required>
        </label>
        <label v-if="rate" class="field">
          <span class="required">{{ base.kind==='pair'?'第二件减免比例':'减免比例' }}</span>
          <div class="unit-input">
            <input v-model.number="discount" type="number" step="0.01" min="0.01" max="100" required><span>%</span>
          </div>
          <small>减 10% 即打九折</small>
        </label>
        <label v-if="base.kind==='points'" class="field">加赠积分<input type="number" min="1" required v-model.number="points"></label>
        <label v-if="base.kind==='minus'" class="option"><input type="checkbox" v-model="repeat">每满一档重复立减</label>
        <label v-if="base.kind==='bundle'" class="field">每组数量
          <input v-model.number="pack" type="number" step="0.001" min="0.001" required>
          <small>每满 {{ qty(milli(pack)) }} 个单位享一次优惠</small>
        </label>
        <div v-if="base.kind==='ladder'" class="span-all stack">
          <div class="row-between">
            <h3>阶梯规则</h3>
            <button type="button" class="btn" @click="levels.push({min:'',amount:'',rate:0})"><Plus :size="15"/>增加一档</button>
          </div>
          <div v-for="(r,i) in levels" :key="i" class="row-tight wrap">
            <label class="field grow">满<input v-model="r.min" type="number" :step="step" min="0" required></label>
            <label class="field grow">立减<input v-model="r.amount" type="number" :step="step" min="0" :required="!r.rate"></label>
            <label class="field grow">减免比例 %<input type="number" step="0.01" v-model.number="r.rate" min="0" max="100"></label>
            <button type="button" class="btn-icon" :disabled="levels.length===1" @click="levels.splice(i,1)" aria-label="删除一档"><Trash2 :size="16"/></button>
          </div>
          <p class="gloss">按消费金额满足的最高档执行。</p>
        </div>
        <template v-if="base.kind==='coupon'">
          <label class="field">活动可发张数<input type="number" v-model.number="quota" min="1" placeholder="不限"></label>
          <label class="field">领券后有效天数<input type="number" v-model.number="days" min="1" placeholder="至活动截止"></label>
          <label class="option"><input type="checkbox" v-model="transfer">允许会员转赠</label>
        </template>
        <label v-if="guarded" class="field">单笔优惠上限<input type="number" :step="step" :min="step" v-model="cap" placeholder="不限"></label>
        <label v-if="base.kind!=='points'" class="field">活动预算<input type="number" :step="step" :min="step" v-model="budget" placeholder="不限"></label>
        <label class="field">{{ base.kind==='coupon'?'每人限领张数':'每位会员次数' }}<input type="number" v-model.number="limit" min="1" placeholder="不限"></label>
        <label class="option" v-if="base.kind!=='points'"><input type="checkbox" v-model="base.stackable">可与其他可叠加活动同享</label>
      </div>
      <div class="form-grid three">
        <label class="field">适用等级<select v-model="base.tier">
          <option value="">不限等级</option><option v-for="v in tierNames" :key="v">{{ v }}</option>
        </select></label>
        <label class="field">商品分类<select v-model="base.category">
          <option value="">全部分类</option><option v-for="v in categories" :key="v">{{ v }}</option>
        </select></label>
        <label class="field">执行优先级<input type="number" v-model.number="base.priority" required></label>
        <label class="field" v-if="base.sku">指定货号<input v-model="base.sku"></label>
      </div>
      <details class="option-box">
        <summary>营业时段与重复日期</summary>
        <div class="stack">
          <div class="option-group">
            <label v-for="(label,i) in week" :key="label" class="option"><input v-model="base.days" type="checkbox" :value="i+1">{{ label }}</label>
          </div>
          <div class="form-grid">
            <label class="field">每天开始时间<input v-model="base.clock_from" type="time"></label>
            <label class="field">每天结束时间<input v-model="base.clock_to" type="time" :min="base.clock_from"></label>
          </div>
          <p class="gloss">未勾选星期时每天有效。时间留空时为全天。</p>
        </div>
      </details>
      <details class="option-box" :open="!!products.length||!!shops.length">
        <summary>门店与商品清单　{{ products.length }} 项商品</summary>
        <label class="option"><input type="checkbox" v-model="base.all_stores">全集团门店参与</label>
        <CampaignCoverage v-model="products" v-model:shops="shops" :all="base.all_stores"/>
      </details>
      <label class="field">内部备注<textarea v-model="base.remark" rows="2" placeholder="可填写档期、陈列要求或分摊约定"/></label>
    </div>
    <template #leading>
      <label class="option"><input type="checkbox" v-model="paused">暂不启用</label>
    </template>
  </Modal>
</template>

<style scoped>
.controls { background:var(--light); padding:16px; border-radius:9px; align-items:end }
.option-box { border:1px solid var(--line); border-radius:9px; padding:12px 15px }
summary { cursor:pointer; color:var(--text); font-weight:var(--medium) }
details[open] summary { margin-bottom:12px }
</style>
