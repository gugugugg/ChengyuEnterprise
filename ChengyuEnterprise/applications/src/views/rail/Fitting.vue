<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { current, issue } from '@/core/district'
import { useRead } from '@/core/lists'
import { notify, useAction } from '@/core/notices'
import { currency } from '@/core/station'
import { money, stamp, milli } from '@/core/format'
import { editions, faces, measures, states, position, type Binding, type Box, type Strip } from '@/core/rail'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'
import Placard from './Placard.vue'

const props=defineProps<{box:Box;slot?:Strip}>()
const emit=defineEmits<{close:[];save:[];open:[string]}>()
const old=props.slot
const occupied=new Set(props.box.items.filter(s=>s.active).map(s=>s.address))
let start=props.box.cabinet*100+props.box.first
while(occupied.has(start))start++
const form=reactive({
  address:old?.address||start,sku:old?.stock||'',voltage:old?.voltage??100,
  heading:old?.heading||'',tail:old?.tail||'',unit:old?.unit||'',face:old?.face||props.box.face,
  edition:old?.edition||(props.box.desk?'desk':'local'),count:old?old.package_milli/1000:1,
})
const path='rail/panels/'+props.box.code
const slotPath=path+'/slots/'+old?.address
const {data,error}=useRead<Binding>(slotPath,current(),!!old)
const {reason,working,perform}=useAction()
const memo=ref('')
const tab=ref('assign')
const status=computed(()=>old?.active?'保存绑定':'确认安装')
const collision=computed(()=>!old&&occupied.has(form.address))
const action=computed(()=>({assign:status.value,cell:'登记电量',remove:'确认摘下'})[tab.value])
function save(){
  perform(async()=>{
    if(tab.value==='assign'){
      const item={...form,package_milli:form.unit==='pack'?milli(form.count):undefined}
      await issue(path+'/bind',{items:[item],memo:memo.value})
    }else{
      await issue(slotPath+'/'+tab.value,{voltage:form.voltage,memo:memo.value})
    }
    notify('已更新签位 '+position(form.address),memo.value||form.sku)
    emit('save')
  },true)
}
</script>

<template>
  <Modal :title="old?'签位 '+old.location:'安装夹条'" :subtitle="box.name+' · '+box.code" size="lg"
    :submit="action" :pending="working" :error="reason||error" :danger="tab==='remove'"
    @close="emit('close')" @submit="save">
    <div class="stack">
      <div v-if="old" class="summary">
        <Placard :screen="old.image" :mask="old.active?'':'已摘下'"/>
        <div>
          <h3>{{old.name}}</h3>
          <p>{{old.sku}}　{{measures[old.unit]}}　{{editions[old.edition]}}</p>
          <p class="subtle">第 {{old.binding}} 次绑定 · {{old.operator}}　{{stamp(old.updated)}}</p>
          <button type="button" v-if="old.booklet" class="btn-link" @click="emit('open',old.booklet)">
            {{old.booklet}}
          </button>
        </div>
      </div>
      <nav class="tabs" v-if="old">
        <button type="button" :aria-pressed="tab==='assign'" @click="tab='assign'">绑定商品</button>
        <button type="button" :aria-pressed="tab==='history'" @click="tab='history'">签位档案</button>
        <button type="button" :aria-pressed="tab==='cell'" @click="tab='cell'">电池</button>
        <button type="button" v-if="old.active" :aria-pressed="tab==='remove'" @click="tab='remove'">摘下夹条</button>
      </nav>
      <div class="form-grid three" v-if="tab==='assign'">
        <label class="field"><span>签位号 · {{position(form.address)}}</span>
          <input v-model.number="form.address" type="number" min="1" max="65535" :readonly="!!old" required>
        </label>
        <label class="field span-2"><span class="required">货号或商品条码</span>
          <input v-model.trim="form.sku" required autofocus>
        </label>
        <p v-if="collision" class="span-all warning">该签位已在用，保存后换为当前商品。</p>
        <label class="field"><span>型号</span>
          <select v-model="form.face">
            <option v-for="(label,k) in faces" :key="k" :value="k">{{label}}</option>
          </select>
        </label>
        <label class="field"><span>取价来源</span>
          <select v-model="form.edition">
            <option v-for="(label,k) in editions" :key="k" :value="k">{{label}}</option>
          </select>
        </label>
        <label class="field"><span>牌面单位</span>
          <select v-model="form.unit">
            <option value="">依商品档案</option>
            <option v-for="(label,k) in measures" :key="k" :value="k">{{label}}</option>
          </select>
        </label>
        <label v-if="form.unit==='pack'" class="field"><span>每组件数</span>
          <input v-model.number="form.count" type="number" min="0.001" step="0.001" required>
        </label>
        <label class="field"><span>牌面简称</span><input v-model.trim="form.heading" placeholder="依商品名称"></label>
        <label class="field"><span>附注</span><input v-model.trim="form.tail" placeholder="默认产地"></label>
      </div>
      <div v-if="tab==='history'&&data" class="grid-wrap surface">
        <table class="grid-table">
          <thead><tr><th>编版号</th><th>编制</th><th>货号</th><th>基价</th><th>牌面</th><th>回条</th></tr></thead>
          <tbody><tr v-for="r in data.labels" :key="r.booklet">
            <td><button class="btn-link" @click="emit('open',r.booklet)">{{r.booklet}}</button></td>
            <td>{{stamp(r.compiled)}} · 第 {{r.generation}} 版</td><td>{{r.sku}}</td>
            <td>{{money(r.amount,currency)}}</td><td>{{money(r.display,currency)}}</td>
            <td><StateTag :terms="states" :value="r.outcome"/></td>
          </tr></tbody>
        </table>
        <p class="tools subtle" v-if="!data.labels.length">暂无编版。</p>
      </div>
      <label v-if="tab==='cell'" class="field"><span>换电后电量（%）</span>
        <input type="number" v-model.number="form.voltage" min="0" max="100" required>
      </label>
      <p v-if="tab==='remove'">从在用签位移除，原编版和回条留存。</p>
      <p v-if="data?.outstanding.length" class="warning">本签位尚有 {{data.outstanding.length}} 张回条未领。</p>
      <label v-if="tab!=='history'" class="field"><span>处理说明</span>
        <input v-model.trim="memo" placeholder="选填">
      </label>
    </div>
  </Modal>
</template>

<style scoped>
.summary { display:grid;grid-template-columns:minmax(235px,40%) 1fr;gap:20px;align-items:center }
.summary p { margin:5px 0 }
.warning { color:var(--copper-dark) }
</style>
