<script setup lang="ts">
import { computed, ref } from 'vue'
import { Barcode, Pencil, Plus, Tags } from 'lucide-vue-next'
import { useRead } from '@/core/lists'
import { useAction,notify } from '@/core/notices'
import { doc,post } from '@/core/rpc'
import { type ItemDetails,storeQuery,storeForm,marginRate } from '@/core/catalog'
import { currency,shop,workstation } from '@/core/station'
import { qty, money,percent,joinText } from '@/core/format'
import DocRef from '@/shared/DocRef.vue'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import ProductEdit from './ProductEdit.vue'
import PriceForm from './PriceForm.vue'
import AddLabels from './AddLabels.vue'
import BarcodeArt from './BarcodeArt.vue'

const props=defineProps<{sku:string}>()
const emit=defineEmits<{close:[];changed:[]}>()
const office=computed(()=>workstation.role==='hq')
const {data:r,error,loading,refresh}=useRead<ItemDetails>(()=>doc('products',props.sku),storeQuery)
const {working,reason,perform}=useAction()
const action=ref('')
const newCode=ref('')
const ratio=ref(1)
const words=ref('')

function saved(product?:ItemDetails) {
  if (product) r.value=product
  else refresh()
  action.value=''
  emit('changed')
}
function link() {
  perform(async()=>{
    const product=await post<ItemDetails>(doc('products',props.sku,'codes'),{
      ...storeForm(),code:newCode.value,ratio:ratio.value,words:words.value,
    })
    notify('附加码已关联',newCode.value)
    newCode.value=words.value=''
    ratio.value=1
    saved(product)
  },true)
}
</script>

<template>
  <Modal
    drawer size="lg" :title="r?.name || '商品详情'"
    :subtitle="shop.name+' · '+sku" @close="emit('close')"
  >
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div class="stack-wide" v-if="r">
        <div class="row-between wrap">
          <div class="row wrap">
            <span class="tag" :class="{green:r.active}">{{ r.active?'在售':'已停售' }}</span>
            <span>{{ joinText([r.category,r.brand,r.size]) }}</span>
          </div>
          <button v-if="office" class="btn" @click="action='edit'"><Pencil :size="15"/>编辑档案</button>
        </div>
        <div class="overview">
          <div>
            <span class="aux">门店售价 · {{ currency }}</span>
            <b class="price-big">{{ money(r.price,currency,true) }}</b> / {{ r.unit }}
            <p class="subtle">可用 {{ qty(r.stock_milli) }} {{ r.unit }}</p>
          </div>
          <div class="label">
            <BarcodeArt :code="r.barcode"/>
            <DocRef :code="r.barcode" label="主条码"/>
          </div>
        </div>
        <dl class="detail-grid three">
          <div><dt>货号</dt><dd><DocRef :code="r.sku" label="货号"/></dd></div>
          <div><dt>计量方式</dt><dd>{{ r.weighted?'按重量':'按件' }} · {{ r.unit }}</dd></div>
          <div><dt>包装数量</dt><dd>{{ r.sale_pack }} {{ r.unit }}</dd></div>
          <div><dt>目录价</dt><dd>{{ money(r.list_price,currency,true) }}</dd></div>
          <div><dt>税率</dt><dd>{{ percent(r.tax_bp) }}</dd></div>
          <div><dt>产地</dt><dd>{{ r.origin || '—' }}</dd></div>
          <template v-if="office">
            <div><dt>成本</dt><dd>{{ money(r.cost,currency,true) }}</dd></div>
            <div><dt>门店毛利率</dt><dd>{{ marginRate(r.price,r.cost) }}</dd></div>
            <div>
              <dt>主供应商</dt>
              <dd>
                <RouterLink v-if="r.supplier" class="btn-link" :to="{path:'/hq/suppliers',query:{id:r.supplier}}">{{ r.supplier }}</RouterLink>
                <span v-else>—</span>
              </dd>
            </div>
          </template>
          <div><dt>保质期</dt><dd>{{ r.shelf_days ? r.shelf_days+' 天' : '—' }}</dd></div>
          <div><dt>建档日</dt><dd>{{ r.created_on }}</dd></div>
          <div><dt>最近修改</dt><dd>{{ r.modified_on || '—' }}</dd></div>
        </dl>
        <hr>
        <div class="row-between wrap">
          <h3 class="row-tight"><Barcode :size="18"/>附加条码</h3>
          <button v-if="office" class="btn-link" @click="action='code'"><Plus :size="15"/>关联条码</button>
        </div>
        <div class="grid-wrap line" v-if="r.codes.length">
          <table class="grid-table small">
            <thead><tr><th>条码</th><th>说明</th><th class="num">折算数量</th><th class="num">折算售价</th></tr></thead>
            <tbody>
              <tr v-for="code in r.codes" :key="code.code">
                <td><DocRef :code="code.code" label="条码"/></td>
                <td>{{ code.words || '—' }}</td>
                <td class="num">{{ code.ratio }} {{ r.unit }}</td>
                <td class="num">{{ money(code.ratio*r.price,currency,true) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-else class="notch">尚未关联附加条码。</p>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="r">
        <RouterLink v-if="office" class="btn-link" :to="{path:'/hq/prices',query:{sku:r.sku}}">调价记录</RouterLink>
        <span class="grow"/>
        <button class="btn" @click="action='labels'"><Tags :size="15"/>制作价签</button>
        <button v-if="office" class="btn-primary" @click="action='price'">门店调价</button>
        <RouterLink v-else-if="r.active" class="btn-primary" :to="{path:'/pos',query:{add:r.sku}}">加入销售单</RouterLink>
      </template>
    </template>
  </Modal>
  <template v-if="r">
    <ProductEdit v-if="action==='edit'" :product="r" @saved="saved" @close="action=''"/>
    <PriceForm v-if="action==='price'" :product="r" @saved="saved()" @close="action=''"/>
    <AddLabels v-if="action==='labels'" :products="[r]" @saved="action=''" @close="action=''"/>
    <Modal
      v-if="action==='code'" title="关联条码" :subtitle="r.name" size="sm"
      submit="保存" :error="reason" :pending="working" @close="action=''" @submit="link"
    >
      <div class="stack">
        <label class="field"><span class="required">附加条码</span><input v-model.trim="newCode" required autofocus></label>
        <label class="field">
          <span class="required">每次扫描折合数量</span>
          <span class="unit-input"><input v-model="ratio" required type="number" min="1" step="1"><span>{{ r.unit }}</span></span>
        </label>
        <label class="field"><span>说明</span><input v-model="words" placeholder="如六瓶装、专柜码"></label>
        <p class="notch">按当前售价，扫描一次为 {{ money(ratio*r.price,currency,true) }}。</p>
      </div>
    </Modal>
  </template>
</template>

<style scoped>
.overview { display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap; padding: 19px 22px; background: var(--light); border-radius: 8px }
.overview .price-big { display: inline-block; margin-block: 5px; color: var(--port) }
.label { display: grid; gap: 2px; justify-items: center; padding: 9px 12px; background: white; border-radius: 4px }
</style>
