<script setup lang="ts">
import { ref } from 'vue'
import { issue } from '@/core/district'
import { notify,useAction } from '@/core/notices'
import type { Product } from '@/core/catalog'
import type { Display } from '@/core/aisles'
import Modal from '@/shared/Modal.vue'
import ProductLookup from '@/shared/ProductLookup.vue'

const props=defineProps<{code:string;date:string;display?:Display}>()
const emit=defineEmits<{close:[];saved:[]}>()
const goods=ref<Product>()
const since=ref(props.date)
const through=ref(props.display?.through||'')
const face=ref(props.display?.face||2)
const depth=ref(props.display?.depth||4)
const pinned=ref(!!props.display?.pinned)
const reason=ref('')
const {working,perform,reason:error}=useAction()
function save(){
  perform(async()=>{
    const sku=props.display?.sku||goods.value!.sku
    await issue('floor/placements',{
      sku,fixture:props.code,since:since.value,through:through.value,face:face.value,depth:depth.value,
      pinned:pinned.value,reason:reason.value||'楼面上架',
    })
    notify('已安排陈列',props.code+' · '+sku)
    emit('saved')
  },true)
}
</script>

<template>
  <Modal :title="display?'调整陈列':'商品上架'" :subtitle="'货架 '+code" submit="登记" :error :pending="working"
    :disabled="!display&&!goods" @close="emit('close')" @submit="save">
    <div class="form-grid">
      <strong v-if="display" class="span-all">{{display.sku}} · {{display.name}}</strong>
      <div v-else class="span-all"><ProductLookup v-model="goods" autofocus/></div>
      <label class="field"><span>排面数</span><input type="number" min="1" v-model="face" required></label>
      <label class="field"><span>每排进深</span><input type="number" min="1" v-model="depth" required></label>
      <label class="field"><span>生效日</span><input type="date" v-model="since" required></label>
      <label class="field"><span>陈列至</span><input type="date" v-model="through" :min="since"></label>
      <label class="row-tight"><input type="checkbox" v-model="pinned">固定陈列</label>
      <p>计划量　{{face*depth}} {{goods?.unit||display?.unit}}</p>
      <label class="field span-all"><span>依据</span><input v-model.trim="reason" placeholder="上架单或楼层通知"></label>
    </div>
  </Modal>
</template>
