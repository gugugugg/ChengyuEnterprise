<script setup lang="ts">
import { ref } from 'vue'
import { read } from '@/core/district'
import { targets, type Award } from '@/core/mall'
import { shop, today } from '@/core/station'
import { percent } from '@/core/format'
import { useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'

defineEmits<{close:[];show:[id:string]}>()
const code=ref('')
const date=ref(today.value)
const source=ref('pos')
const data=ref<Award>()
const {working,perform,reason}=useAction()
function check(){
  perform(async()=>{
    data.value=await read<Award>('mall/allocation',{sku:code.value,date:date.value,source:source.value})
  },true)
}
</script>

<template>
  <Modal title="查商品归属" :subtitle="shop.name" size="lg" submit="按当日规则查看" :pending="working" :error="reason"
    @close="$emit('close')" @submit="check">
    <div class="stack" @input="data=undefined">
      <label class="field"><span>货号</span><input autofocus v-model.trim="code" required></label>
      <div class="form-grid">
        <label class="field"><span>营业日</span><input type="date" v-model="date" required></label>
        <label class="field"><span>收银渠道</span><select v-model="source">
          <option value="pos">柜台</option><option value="mobile">移动端</option><option value="kiosk">自助</option>
        </select></label>
      </div>
      <template v-if="data">
        <h3>{{data.name}}　{{data.brand}} · {{data.category}}</h3>
        <dl class="paper-band">
          <div><dt>联营</dt><dd>{{percent(data.share_bp)}}</dd></div>
          <div><dt>自营</dt><dd>{{percent(data.self_bp)}}</dd></div>
          <div><dt>命中归属</dt><dd>{{data.awarded.length}} <span>柜</span></dd></div>
        </dl>
        <p v-if="data.collision" class="gloss">同档归属重叠，请核定分摊比例。</p>
        <div v-if="data.matches.length" class="surface grid-wrap"><table class="grid-table">
          <thead><tr><th>专柜</th><th>匹配依据</th><th>优先级</th><th>登记份额</th><th>实际分摊</th></tr></thead>
          <tbody><tr v-for="r in data.matches" :key="r.id">
            <td><button type="button" class="btn-link" @click="$emit('show',r.lease)">{{r.trade_name}}</button></td>
            <td>{{targets[r.kind]}}　{{r.value}}</td><td>{{r.priority}}</td><td>{{percent(r.share_bp)}}</td>
            <td>{{percent(data.awarded.find(a=>a.rule_id===r.id)?.share_bp||0)}}</td>
          </tr></tbody>
        </table></div>
      </template>
    </div>
  </Modal>
</template>
