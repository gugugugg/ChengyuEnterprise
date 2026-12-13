<script setup lang="ts">
import { computed,ref } from 'vue'
import { Filter, FolderPlus, Plus, RefreshCw, Tags, X } from 'lucide-vue-next'
import { useList,useRead,useSelection } from '@/core/lists'
import { useJump } from '@/core/params'
import { currency,shop,shopId,today,workstation } from '@/core/station'
import { money,qty,percent } from '@/core/format'
import { type Product,type ItemGroup, storeQuery,productColumns } from '@/core/catalog'
import RecordSet from '@/shared/RecordSet.vue'
import SearchInput from '@/shared/SearchInput.vue'
import DocRef from '@/shared/DocRef.vue'
import Download from '@/shared/Download.vue'
import ProductCard from './ProductCard.vue'
import ProductEdit from './ProductEdit.vue'
import AssignGroup from './AssignGroup.vue'
import AddLabels from './AddLabels.vue'

const {read,consume}=useJump()
const office=computed(()=>workstation.role==='hq')
const category=ref(read('category'))
const group=ref(read('group'))
const supplier=ref(read('supplier'))
const state=ref(read('active'))
const weighed=ref(false)
const sort=ref('')
const additional=ref(Boolean(supplier.value))
const costs=ref(false)
const choice=ref(read('id'))
const action=ref('')
const categories=useRead<string[]>('categories')
const groups=useRead<ItemGroup[]>('assortments',storeQuery)
const feed=useList<Product>('products',()=>({
  ...storeQuery(),category:category.value,group:group.value,active:state.value,
  supplier:supplier.value,weighted:weighed.value||undefined,sort:sort.value,
}))
feed.search.value=read('q')
feed.find()
const {selection,selected,toggle,togglePage,clear}=useSelection<Product>()
const checked=computed(()=>!!feed.items.value.length && feed.items.value.every(row=>selection.value.has(row.id)))
const partial=computed(()=>!checked.value && feed.items.value.some(row=>selection.value.has(row.id)))
function reset() {
  feed.search.value = category.value = group.value = state.value = supplier.value = sort.value = ''
  weighed.value=false
  feed.find()
}
function created(row:Product) {
  action.value=''
  choice.value=row.sku
  feed.refresh()
}
function assigned(name:string) {
  action.value=''
  clear()
  reset()
  groups.refresh()
  group.value=name
  feed.refresh()
}
function close() {
  choice.value=''
  if (read('id')) consume('id')
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div>
        <h1>{{ office?'商品档案':'商品查询' }}</h1>
        <p>{{ shop.name }}　·　{{ currency }}　·　库存为本店可用量</p>
      </div>
      <div class="actions">
        <Download
          path="products" :query="feed.params.value" :columns="productColumns(currency,office&&costs)"
          :file="'商品档案_'+shopId+'_'+today"
        />
        <button v-if="office" class="btn-primary" @click="action='new'"><Plus :size="17"/>新增商品</button>
        <RouterLink v-else to="/pos" class="btn-primary">返回收银台</RouterLink>
      </div>
    </header>
    <section class="surface">
      <div class="tools">
        <SearchInput v-model="feed.search.value" placeholder="货号、品名、条码或品牌" @submit="feed.find"/>
        <select v-model="category" aria-label="商品分类">
          <option value="">全部分类</option>
          <option v-for="item in categories.data.value" :key="item">{{ item }}</option>
        </select>
        <select v-model="group" aria-label="门店分组">
          <option value="">全部分组</option>
          <option v-for="item in groups.data.value" :key="item.name" :value="item.name">{{ item.name }} · {{ item.items }}</option>
        </select>
        <select v-model="state" aria-label="上架状态">
          <option value="">全部状态</option>
          <option value="1">在售</option>
          <option value="0">已停售</option>
        </select>
        <button class="btn" @click="additional=!additional"><Filter :size="15"/>更多筛选</button>
        <button class="btn-link" @click="reset">清除</button>
        <button class="btn-icon push" title="刷新" @click="feed.refresh"><RefreshCw :size="16"/></button>
      </div>
      <div v-if="additional" class="tools extra">
        <input v-model.trim="supplier" placeholder="供应商编码" aria-label="供应商编码">
        <select v-model="sort" aria-label="排序">
          <option value="">按货号</option>
          <option value="price">按目录价</option>
          <option value="name">按名称</option>
          <option value="recent">最近修改</option>
        </select>
        <label class="option"><input v-model="weighed" type="checkbox">仅称重商品</label>
        <label class="option" v-if="office"><input v-model="costs" type="checkbox">显示成本与税率</label>
      </div>
      <div v-if="selected.length" class="selection row wrap">
        <span>已选 {{ selected.length }} 个商品</span>
        <button class="btn-link" @click="action='group'"><FolderPlus :size="15"/>加入分组</button>
        <button class="btn-link" @click="action='labels'"><Tags :size="15"/>制作价签</button>
        <button class="btn-link push" @click="clear"><X :size="14"/>取消选择</button>
      </div>
      <RecordSet :source="feed" v-slot="{items}" scroll label="未找到商品" hint="可用货号、条码、品牌或部分品名检索">
        <table class="grid-table">
          <thead>
            <tr>
              <th class="fit"><input type="checkbox" aria-label="选择本页" :checked="checked" :indeterminate="partial" @change="togglePage(items)"></th>
              <th>品名 / 货号</th><th>主条码</th><th>分类</th><th>规格 / 单位</th>
              <th class="num">门店售价</th><th class="num">可用</th>
              <template v-if="office && costs"><th class="num">成本</th><th class="num">税率</th></template>
              <th>状态</th><th class="stick">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in items" :key="r.id" class="clickable" :data-selected="selection.has(r.id)" @click="choice=r.sku">
              <td @click.stop><input type="checkbox" :checked="selection.has(r.id)" :aria-label="'选择'+r.sku" @change="toggle(r)"></td>
              <td><div class="main-item">{{ r.name }}</div><span class="aux"><DocRef :code="r.sku" label="货号"/></span></td>
              <td class="mono">{{ r.barcode }}</td>
              <td class="nowrap">{{ r.category }}</td>
              <td class="nowrap">{{ r.size || '—' }} / {{ r.unit }}<span class="aux" v-if="r.weighted">称重</span></td>
              <td class="num weight">
                {{ money(r.price,currency) }}<span class="aux" v-if="r.price!==r.list_price">目录 {{ money(r.list_price,currency) }}</span>
              </td>
              <td class="num" :class="{warning:r.stock_milli<=0}">{{ qty(r.stock_milli) }}</td>
              <template v-if="office && costs">
                <td class="num">{{ money(r.cost,currency) }}</td><td class="num">{{ percent(r.tax_bp) }}</td>
              </template>
              <td><span class="tag" :class="{green:r.active}">{{ r.active?'在售':'已停售' }}</span></td>
              <td class="stick fit"><button class="btn-link">详情</button></td>
            </tr>
          </tbody>
        </table>
      </RecordSet>
    </section>
    <ProductCard v-if="choice" :sku="choice" @close="close" @changed="feed.refresh"/>
    <ProductEdit v-if="action==='new'" @saved="created" @close="action=''"/>
    <AssignGroup v-if="action==='group'" :products="selected" :groups="groups.data.value||[]" @saved="assigned" @close="action=''"/>
    <AddLabels v-if="action==='labels'" :products="selected" @close="action=''" @saved="clear();action=''"/>
  </main>
</template>

<style scoped>
.extra { padding-top: 0 }
.selection { background: var(--mist); padding: 12px var(--space); color: var(--port); font-size: 13px }
</style>
