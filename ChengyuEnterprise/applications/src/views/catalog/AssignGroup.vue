<script setup lang="ts">
import { ref,computed } from 'vue'
import { get,post,type Page } from '@/core/rpc'
import { shop } from '@/core/station'
import { notify,useAction } from '@/core/notices'
import { type ItemGroup,type Product,storeQuery,storeForm } from '@/core/catalog'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{products:Product[];groups:ItemGroup[]}>()
const emit=defineEmits<{close:[];saved:[name:string]}>()
const name=ref('')
const mode=ref('append')
const current=computed(()=>props.groups.find(x=>x.name===name.value))
const {working,perform,reason}=useAction()

function save() {
  perform(async()=>{
    const members=new Set<string>()
    if (current.value && mode.value==='append') {
      const previous=await get<Page<Product>>('products',{...storeQuery(),group:current.value.name})
      for (const row of previous.items) members.add(row.sku)
    }
    for (const product of props.products) members.add(product.sku)
    await post('assortments',{...storeForm(),name:name.value,skus:Array.from(members)})
    notify('门店分组已保存',name.value)
    emit('saved',name.value)
  },true)
}
</script>

<template>
  <Modal
    title="加入商品分组" :subtitle="shop.name+' · 已选 '+products.length+' 个商品'"
    submit="保存分组" size="md" :disabled="!name" :error="reason" :pending="working"
    @submit="save" @close="emit('close')"
  >
    <div class="stack-wide">
      <label class="field">
        <span class="required">分组名称</span>
        <input v-model.trim="name" placeholder="输入新名称，或选择已有分组" required autofocus list="saved-groups">
        <datalist id="saved-groups"><option v-for="g in groups" :key="g.name" :value="g.name">{{ g.items }} 个商品</option></datalist>
      </label>
      <div class="option-group" v-if="current">
        <label class="option"><input type="radio" v-model="mode" value="append">追加到原有 {{ current.items }} 个商品</label>
        <label class="option"><input type="radio" v-model="mode" value="replace">用所选商品覆盖原分组</label>
      </div>
      <p class="notch">分组用于本店的商品检索与收银快捷选择。</p>
      <div class="products">
        <div v-for="r in products" :key="r.sku" class="row-between">
          <span>{{ r.name }}</span><code>{{ r.sku }}</code>
        </div>
      </div>
    </div>
  </Modal>
</template>

<style scoped>
.products { max-height: 245px; overflow: auto }
.products .row-between { padding-block: 7px; border-bottom: 1px solid var(--rule) }
</style>
