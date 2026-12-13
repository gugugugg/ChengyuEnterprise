<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { separate, columns, type Sheet } from '@/core/register'
import { regions, units } from '@/core/format'

const props=defineProps<{family:string}>()
const output=defineModel<Sheet>({required:true})
const form=ref<Record<string,string|boolean>>({})
const numbers=ref('')
const more=ref(false)
const extra:Record<string,string[]>={
  item:['category','brand','supplier','assortment','weighted','active'],
  member:['area','tier','region','status','source','favorite_store'],
  vendor:['grade','region','status','currency'],
  campaign:['kind','tier','category','sku'],
}
const names:Record<string,string>={
  ...columns,assortment:'门店品组',favorite_store:'常购店',source:'入会渠道',area:'会籍范围',
}
const choices:Record<string,Record<string,string>>={
  area:{store:'本店',region:'本地区',network:'全网'},region:regions,currency:units,
  weighted:{1:'称重',0:'计件'},active:{1:'在售',0:'下架'},
}
const visible=computed(()=>extra[props.family]||[])
function clear() {
  form.value=props.family==='member'?{area:'store'}:{}
  numbers.value=''
}
watch(()=>props.family,clear,{immediate:true})
watch([numbers,form],()=>{
  const rows:Sheet={}
  for(const [k,value] of Object.entries(form.value)) {
    if(value!=='')rows[k]=['active','weighted'].includes(k)?Number(value):value
  }
  if(numbers.value.trim())rows.numbers=separate(numbers.value)
  output.value=rows
},{immediate:true,deep:true})
</script>

<template>
  <div class="stack">
    <label class="field">
      <span>指定编号</span><textarea v-model="numbers" rows="2" placeholder="可以粘贴多行编号，留空按条件抽取"></textarea>
    </label>
    <label class="field"><span>名称或编号含</span><input v-model.trim="form.q" type="search"></label>
    <div class="form-grid">
      <label class="field"><span>起始编号</span><input v-model.trim="form.first"></label>
      <label class="field"><span>终止编号</span><input v-model.trim="form.last"></label>
    </div>
    <div class="row-between">
      <button type="button" class="btn-link" :aria-expanded="more" @click="more=!more">{{more?'收起类别条件':'按类别细分'}}</button>
      <button type="button" class="btn-link" @click="clear">清空条件</button>
    </div>
    <div v-if="more" class="form-grid">
      <label class="field" v-for="k in visible" :key="k">
        <span>{{names[k]||k}}</span>
        <select v-if="choices[k]" v-model="form[k]">
          <option v-if="k!=='area'" :value="undefined">不限</option>
          <option v-for="(name,key) in choices[k]" :key="key" :value="key">{{name}}</option>
        </select>
        <input v-else v-model.trim="form[k]">
      </label>
      <label v-if="family==='vendor'" class="row-tight"><input v-model="form.listed" type="checkbox">有商品在售</label>
      <label v-if="family==='campaign'" class="row-tight"><input v-model="form.past" type="checkbox">含已结束的活动</label>
    </div>
  </div>
</template>
