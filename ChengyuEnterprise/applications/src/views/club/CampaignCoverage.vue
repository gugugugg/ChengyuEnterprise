<script setup lang="ts">
import { ref } from 'vue'
import { Trash2 } from 'lucide-vue-next'
import { type Product } from '@/core/catalog'
import { type Qualifier,relations } from '@/core/marketing'
import { stores,shopId,currency } from '@/core/station'
import ProductLookup from '@/shared/ProductLookup.vue'
import StepQty from '@/shared/StepQty.vue'

const products=defineModel<Qualifier[]>({required:true})
const shops=defineModel<string[]>('shops',{required:true})
const props=defineProps<{base?:string|null;all?:boolean}>()
const relation=ref('include')
function add(p:Product) {
  const existing=products.value.find(x=>x.sku===p.sku)
  if (existing) existing.relation=relation.value
  else products.value.push({sku:p.sku,name:p.name,weighted:p.weighted,relation:relation.value,qty_milli:1000})
}
</script>

<template>
  <div class="stack-wide">
    <div class="stack-tight" v-if="!all">
      <h3>同步参与的门店</h3>
      <div class="option-group">
        <label class="option" v-for="s in stores.filter(t=>t.id!==(props.base||shopId)&&t.currency===currency)" :key="s.id">
          <input type="checkbox" :value="s.id" v-model="shops">{{ s.name }}
        </label>
      </div>
      <p class="gloss">主办门店始终参与，可勾选使用同一币种的其他门店。</p>
    </div>
    <div class="stack">
      <h3>商品清单</h3>
      <div class="row-tight wrap">
        <select v-model="relation" aria-label="清单关系">
          <option v-for="(name,k) in relations" :key="k" :value="k">{{ name }}</option>
        </select>
        <ProductLookup class="grow" repeated @select="add" placeholder="搜索并添加商品"/>
      </div>
      <p class="gloss">参与清单为空时按活动分类选品。排除商品不计入门槛，必须购买的商品全部达量后才可享受优惠。</p>
      <div class="grid-wrap line" v-if="products.length">
        <table class="grid-table">
          <thead><tr><th>商品</th><th>适用关系</th><th>最低购买量</th><th></th></tr></thead>
          <tbody>
            <tr v-for="(r,i) in products" :key="r.sku">
              <td>{{ r.name }}<span class="aux">{{ r.sku }}</span></td>
              <td>
                <select v-model="r.relation" :aria-label="r.name+'适用条件'">
                  <option v-for="(name,k) in relations" :key="k" :value="k">{{ name }}</option>
                </select>
              </td>
              <td><StepQty v-if="r.relation==='required'" v-model="r.qty_milli" :weighted="r.weighted??true" :label="r.name+'最低数量'"/><span v-else>—</span></td>
              <td class="fit">
                <button type="button" class="btn-icon" :aria-label="'移除'+r.name" @click="products.splice(i,1)"><Trash2 :size="15"/></button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
