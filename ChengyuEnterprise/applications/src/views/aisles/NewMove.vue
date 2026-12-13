<script setup lang="ts">
import { computed,ref } from 'vue'
import { X } from 'lucide-vue-next'
import { issue,read } from '@/core/district'
import { today } from '@/core/station'
import { previousMonth } from '@/core/format'
import { useAction,notify } from '@/core/notices'
import type { Product } from '@/core/catalog'
import type { Advice,Adjustment,Fixture,Move,Position } from '@/core/aisles'
import Modal from '@/shared/Modal.vue'
import ProductLookup from '@/shared/ProductLookup.vue'

const props=defineProps<{fixtures:Fixture[];advice?:Advice[];month?:string}>()
const emit=defineEmits<{close:[];saved:[id:string]}>()
const title=ref('')
const effective=ref(today.value)
const through=ref('')
const extra=ref(false)
const release=ref(false)
const month=ref(props.month||previousMonth(today.value))
const lines=ref<Move[]>(props.advice?.map(r=>({...r}))||[])
const source=ref<Position>()
const kind=ref('input')
const automatic=computed(()=>kind.value==='auto')
const minimum=ref(2)
const separation=ref(4)
const slots=ref(6)
const {perform,working,reason}=useAction()
function find(p:Product){
  perform(async()=>{
    const result=await read<Position>('floor/find',{sku:p.sku,date:effective.value})
    source.value=result
    if(result.items.length===1)append(0)
  },true)
}
function append(index:number){
  const r=source.value!.items[index]
  lines.value.push({
    name:source.value!.product.name,sku:r.sku,original:r.fixture,destination:'',
    face:r.face,depth:r.depth,reason:'现场调整',priority:lines.value.length+1,expected:0,
  })
  source.value=undefined
}
function save(){
  perform(async()=>{
    const record=await issue<Adjustment>('floor/proposals',{
      title:title.value,effective:effective.value,month:month.value,extra:extra.value,
      through:through.value||undefined,release:release.value,
      ...(automatic.value?{minimum:minimum.value,separation:separation.value,slots:slots.value}:{lines:lines.value}),
    })
    notify('已登记调架申请',record.id)
    emit('saved',record.id)
  },true)
}
</script>

<template>
  <Modal title="调架申请" size="xl" submit="登记申请" :pending="working" :error="reason" :disabled="!automatic&&!lines.length"
    @submit="save" @close="emit('close')">
    <div class="stack">
      <div class="actions">
        <label class="field grow"><span>申请主题</span><input required v-model.trim="title" placeholder="如 周末早餐推荐调整"></label>
        <label class="field"><span>样本月</span><input type="month" required v-model="month"></label>
        <label class="field"><span>生效日</span><input type="date" required v-model="effective"></label>
        <label class="field"><span>陈列至</span><input type="date" :min="effective" v-model="through"></label>
      </div>
      <div class="actions">
        <label class="field-inline">制单依据<select v-model="kind">
          <option value="input">录入商品</option><option value="auto">自动提取联购建议</option>
        </select></label>
        <label class="row-tight"><input type="checkbox" v-model="extra">加点陈列，保留原货位</label>
        <label class="row-tight"><input type="checkbox" v-model="release">品类经理已同意解除固定</label>
      </div>
      <div v-if="automatic" class="form-grid three">
        <label class="field"><span>最少同购笔数</span><input type="number" v-model="minimum" min="1" required></label>
        <label class="field"><span>原位至少相隔步数</span><input type="number" v-model="separation" min="1" required></label>
        <label class="field"><span>本次调整品种上限</span><input type="number" v-model="slots" min="1" required></label>
      </div>
      <template v-else>
        <ProductLookup repeated placeholder="按货号或名称选择在架商品" @select="find"/>
        <div v-if="source" class="actions">
          <span>{{source.product.name}}　{{source.items.length?'选择原货位':'未在本店陈列'}}</span>
          <button type="button" v-for="(r,i) in source.items" :key="r.id" class="btn" @click="append(i)">{{r.fixture}} · {{r.description}}</button>
        </div>
        <div class="grid-wrap">
          <table class="grid-table">
            <thead><tr><th>商品</th><th>原位</th><th>目的货架</th><th class="num">排面</th><th class="num">进深</th><th>理由</th><th/></tr></thead>
            <tbody><tr v-for="(r,i) in lines" :key="i">
              <td>{{r.name}}<p class="subtle">{{r.sku}}</p></td>
              <td>{{r.original}}</td>
              <td><select v-model="r.destination" required :aria-label="'目标货架 '+r.name">
                <option value="">请选择</option>
                <option v-for="s in fixtures.filter(s=>s.capacity&&s.code!==r.original)" :key="s.code" :value="s.code">{{s.code}} {{s.name}} · 余{{s.remaining}}</option>
              </select></td>
              <td><input type="number" class="qty-field" :aria-label="'排面 '+r.name" min="1" v-model="r.face" required></td>
              <td><input type="number" class="qty-field" :aria-label="'进深 '+r.name" min="1" v-model="r.depth" required></td>
              <td><input class="text-field" v-model="r.reason" :aria-label="'依据 '+r.name"></td>
              <td><button type="button" class="btn-icon" @click="lines.splice(i,1)" aria-label="撤行"><X :size="16"/></button></td>
            </tr></tbody>
          </table>
        </div>
      </template>
    </div>
  </Modal>
</template>
