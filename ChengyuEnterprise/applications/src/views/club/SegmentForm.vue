<script setup lang="ts">
import { computed,reactive,ref,shallowRef,watch } from 'vue'
import { post } from '@/core/rpc'
import { storeForm,storeQuery } from '@/core/catalog'
import { type Audience,type SegmentFilter } from '@/core/marketing'
import { sources,tierNames } from '@/core/club'
import { amountStep,money,numeric,toMinor } from '@/core/format'
import { useRead } from '@/core/lists'
import { shopId,stores,currency } from '@/core/station'
import { notify,useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'

interface Estimate {
  members:number
  stores:number
  lifetime_spend:number
  points:number
  balance:number
  visits:number
}
const emit=defineEmits<{close:[];saved:[value:Audience]}>()
const {perform,working,reason}=useAction()
const {data:categories}=useRead<string[]>('categories',storeQuery)
const title=ref('')
const description=ref('')
const ids=ref('')
const inputs=reactive({
  store_id:shopId.value,favorite_store:'',source:'',tier:'',birthday_month:'',inactive_days:'',
  joined_after:'',min_points:'',balance_below:'',min_spend:'',category:'',visits:'',unused_coupons:false,level_due:'',
})
const stats=shallowRef<Estimate>()
const filter=computed(()=>{
  const params:SegmentFilter={}
  for (const [key,v] of Object.entries(inputs)) {
    if (v===''||v===false) continue
    params[key]=key==='min_spend'||key==='balance_below'?toMinor(String(v),currency.value):v
  }
  if (ids.value.trim()) params.ids=ids.value.trim().split(/[\s,，]+/)
  return params
})
watch(filter,()=>stats.value=undefined)
function estimate() {
  const criteria=filter.value
  perform(async()=>{
    const result=await post<Estimate>('segments/preview',{...storeForm(),member_filter:criteria})
    if (criteria===filter.value) stats.value=result
  },true)
}
function save() {
  perform(async()=>{
    const audience=await post<Audience>('segments',{
      ...storeForm(),title:title.value,description:description.value,member_filter:filter.value,
    })
    notify('客群已保存',audience.id)
    emit('saved',audience)
  },true)
}
</script>

<template>
  <Modal size="lg" title="新建客群" submit="保存客群" :pending="working" :error="reason"
    :disabled="!title.trim()" @submit="save" @close="emit('close')">
    <div class="stack-wide">
      <div class="form-grid">
        <label class="field"><span class="required">客群名称</span><input v-model.trim="title" required autofocus></label>
        <label class="field">用途说明<input v-model="description" placeholder="如会员日唤回"></label>
      </div>
      <h3>会员条件</h3>
      <div class="form-grid three">
        <label class="field">登记门店<select v-model="inputs.store_id">
          <option value="">不限门店</option><option v-for="s in stores" :key="s.id" :value="s.id">{{ s.name }}</option>
        </select></label>
        <label class="field">常用门店<select v-model="inputs.favorite_store">
          <option value="">不限门店</option><option v-for="s in stores" :key="s.id" :value="s.id">{{ s.name }}</option>
        </select></label>
        <label class="field">会员来源<select v-model="inputs.source">
          <option value="">全部来源</option><option v-for="(v,k) in sources" :key="k" :value="k">{{ v }}</option>
        </select></label>
        <label class="field">会员等级<select v-model="inputs.tier">
          <option value="">全部等级</option><option v-for="v in tierNames" :key="v">{{ v }}</option>
        </select></label>
        <label class="field">生日月<select v-model="inputs.birthday_month">
          <option value="">不限月份</option><option v-for="i in 12" :key="i" :value="i">{{ i }} 月</option>
        </select></label>
        <label class="field">入会自<input type="date" v-model="inputs.joined_after"></label>
        <label class="field">积分不少于<input type="number" min="0" v-model="inputs.min_points"></label>
        <label class="field">储值余额低于 · {{ currency }}<input type="number" min="0" :step="amountStep(currency)" v-model="inputs.balance_below"></label>
        <label class="field">累计消费至少 · {{ currency }}<input type="number" min="0" :step="amountStep(currency)" v-model="inputs.min_spend"></label>
        <label class="field">消费次数不少于<input type="number" min="1" v-model="inputs.visits"></label>
        <label class="field">未到店超过天数<input type="number" min="1" v-model="inputs.inactive_days"></label>
        <label class="field">买过的分类<select v-model="inputs.category">
          <option value="">不限分类</option><option v-for="v in categories" :key="v">{{ v }}</option>
        </select></label>
        <label class="field">等级到期不晚于<input type="date" v-model="inputs.level_due"></label>
        <label class="option"><input type="checkbox" v-model="inputs.unused_coupons">持有未使用券</label>
        <label class="field span-all">指定会员编号<input v-model="ids" placeholder="可选，用逗号或空格分隔"></label>
      </div>
      <dl class="ribbon" v-if="stats">
        <div><dt>匹配人数</dt><dd>{{ numeric(stats.members) }}</dd></div>
        <div><dt>涉及门店</dt><dd>{{ numeric(stats.stores) }}</dd></div>
        <div><dt>累计消费次数</dt><dd>{{ numeric(stats.visits||0) }}</dd></div>
        <div><dt>可用积分</dt><dd>{{ numeric(stats.points||0) }}</dd></div>
        <div v-if="inputs.store_id"><dt>消费合计</dt><dd>{{ money(stats.lifetime_spend||0,currency) }}</dd></div>
      </dl>
    </div>
    <template #leading><button type="button" class="btn" :disabled="working" @click="estimate">测算人数</button></template>
  </Modal>
</template>
