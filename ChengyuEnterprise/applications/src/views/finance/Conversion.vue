<script setup lang="ts">
import { computed,reactive,ref,shallowRef,watch } from 'vue'
import { ArrowDownUp, FileDown, Plus, X } from 'lucide-vue-next'
import { post } from '@/core/rpc'
import { shop,today } from '@/core/station'
import { storeForm } from '@/core/catalog'
import { type BatchConversion,type MoneyResult,streams } from '@/core/forex'
import { type Currency,units,regions,toMinor,fromMinor,amountStep,money } from '@/core/format'
import { useAction } from '@/core/notices'
import { saveSheet } from '@/core/export'
import Modal from '@/shared/Modal.vue'

interface Input {
  seq:number
  ref:string
  source:Currency
  amount:number|string
}
defineEmits<{close:[]}>()
const {working,perform,reason}=useAction()
const target=ref<Currency>(shop.value.currency)
let seq=0
const newRow=(source:Currency):Input=>({seq:++seq,ref:'',source,amount:''})
const rows=ref<Input[]>([newRow(target.value==='USD'?'CNY':'USD')])
const lines=shallowRef<BatchConversion>()
const date=ref(today.value)
const side=ref('mid')
const region=ref(shop.value.region)
const stream=ref('retail')
const opening=ref<number|string>('')
const rounding=ref('retail')
const step=ref<number|string>('')
const details=ref(false)
const fee=reactive({percent:'',minimum:'',maximum:'',fixed:'',inclusive:true})
const choices:Record<string,string>={retail:'四舍五入',even:'四舍六入五成双',ceil:'向上',floor:'向下',trunc:'取整'}
const ready=computed(()=>rows.value.every(r=>r.amount!==''))
const sourceRows=computed(()=>rows.value.map(r=>({
  ref:r.ref,source:r.source,amount:toMinor(r.amount,r.source),
  maximum:toMinor(fee.maximum,r.source),
})))
const payload=computed(()=>({
  ...storeForm(),date:date.value,stream:stream.value,side:side.value,region:region.value,
  target:target.value,rounding:rounding.value,cash_step:toMinor(step.value,target.value)||1,
  fee_bp:Math.round(Number(fee.percent)*100),inclusive:fee.inclusive,
  minimum:toMinor(fee.minimum,target.value),fixed:toMinor(fee.fixed,target.value),
  opening:toMinor(opening.value,target.value),
}))
watch([sourceRows,payload],()=>{lines.value=undefined;reason.value=''})
function add() {
  rows.value.push(newRow(rows.value[rows.value.length-1].source))
}
function reverse() {
  const previous=target.value
  const current=rows.value[0]
  target.value=current.source
  current.source=previous
  if (lines.value) current.amount=fromMinor(lines.value.lines[0].credited,previous)
  step.value=''
}
function compute() {
  perform(async()=>{
    const config=payload.value
    const input=sourceRows.value
    let result:BatchConversion
    if (input.length===1) {
      const line=await post<MoneyResult>('fx/convert',{...config,...input[0]})
      const balance=config.opening+line.credited
      result={
        balance,currency:line.target,fees:line.fee,
        lines:[{...line,line:1,ref:input[0].ref,balance}],
        summary:[{currency:line.source,amount:line.amount,credited:line.credited,fees:line.fee,rows:1}],
      }
    } else {
      result=await post<BatchConversion>('fx/convert-lines',{...config,lines:input})
    }
    if (sourceRows.value===input&&payload.value===config) lines.value=result
  },true)
}
function save(r:BatchConversion) {
  const format=(n:number)=>fromMinor(n,r.currency)
  saveSheet('汇兑_'+date.value+'_'+r.currency,
    ['序号','备注','牌价日','原币','金额','目标币','交叉汇率','折算金额','现钞尾差','手续费','扣账','入账','余额','原币牌价单','目标牌价单'],
    r.lines.map(i=>[i.line,i.ref,i.date,i.source,fromMinor(i.amount,i.source),i.target,i.rate,
      format(i.booked),format(i.adjustment),format(i.fee),format(i.charged),format(i.credited),format(i.balance),i.source_ref,i.target_ref]))
}
</script>

<template>
  <Modal size="lg" title="汇兑试算" subtitle="牌价与取整按各币种最小结算单位计算"
    submit="试算" :pending="working" :error="reason" :disabled="!ready" @close="$emit('close')" @submit="compute">
    <div class="stack">
      <div class="form-grid three">
        <label class="field">牌价日<input type="date" v-model="date" required></label>
        <label class="field">地区
          <select v-model="region"><option v-for="(name,key) in regions" :key :value="key">{{ name }}</option></select>
        </label>
        <label class="field">取价用途
          <select v-model="stream"><option v-for="(name,key) in streams" :key :value="key">{{ name }}</option></select>
        </label>
        <label class="field">报价方向
          <select v-model="side"><option value="mid">中间价</option><option value="buy">买入</option><option value="sell">卖出</option></select>
        </label>
        <label class="field">目标币种
          <select v-model="target" @change="step=''">
            <option v-for="(name,key) in units" :key :value="key">{{ key }} · {{ name }}</option>
          </select>
        </label>
        <label class="field">期初余额<input type="number" :step="amountStep(target)" v-model="opening" placeholder="0"></label>
      </div>
      <div class="stack-tight">
        <div class="row-between">
          <h3>待兑换款项</h3>
          <div class="actions">
            <button type="button" class="btn-link" v-if="rows.length===1" @click="reverse"><ArrowDownUp :size="15"/>反向</button>
            <button type="button" class="btn-link" @click="add"><Plus :size="16"/>新增一笔</button>
          </div>
        </div>
        <div class="conversion-input" v-for="(line,i) in rows" :key="line.seq">
          <select v-model="line.source" :aria-label="'原币种'+(i+1)">
            <option v-for="(name,key) in units" :key :value="key">{{ key }} · {{ name }}</option>
          </select>
          <input type="number" v-model="line.amount" required placeholder="原币金额" :step="amountStep(line.source)"
            :aria-label="'原币金额'+(i+1)" :autofocus="!i">
          <input type="text" v-model.trim="line.ref" :aria-label="'备注'+(i+1)" placeholder="单据号或备注">
          <button type="button" v-if="rows.length>1" class="btn-icon" :aria-label="'移除第'+(i+1)+'笔'" @click="rows.splice(i,1)">
            <X :size="16"/>
          </button>
        </div>
      </div>
      <details class="notch" :open="details" @toggle="details=($event.target as HTMLDetailsElement).open">
        <summary>手续费和取整规则　·　以目标币 {{ target }} 计</summary>
        <div class="form-grid three">
          <label class="field">手续费率（%）<input type="number" v-model="fee.percent" min="0" step="0.01" placeholder="0"></label>
          <label class="field">最低手续费<input type="number" v-model="fee.minimum" min="0" :step="amountStep(target)" placeholder="无"></label>
          <label class="field">封顶手续费<input type="number" v-model="fee.maximum" min="0" :step="amountStep(target)" placeholder="无"></label>
          <label class="field">每笔固定费<input type="number" v-model="fee.fixed" min="0" :step="amountStep(target)" placeholder="0"></label>
          <label class="field">取整方式
            <select v-model="rounding"><option v-for="(label,key) in choices" :key :value="key">{{ label }}</option></select>
          </label>
          <label class="field">现钞步长<input type="number" v-model="step" :min="amountStep(target)" :step="amountStep(target)" :placeholder="String(amountStep(target))"></label>
          <label class="row-tight"><input type="checkbox" v-model="fee.inclusive">价内扣费</label>
        </div>
      </details>
      <template v-if="lines">
        <dl class="ribbon">
          <div><dt>实际入账 · {{ target }}</dt><dd class="price">{{ money(lines.balance-payload.opening,target) }}</dd></div>
          <div><dt>手续费合计</dt><dd>{{ money(lines.fees,target) }}</dd></div>
          <div><dt>期末余额</dt><dd>{{ money(lines.balance,target) }}</dd></div>
        </dl>
        <div class="grid-wrap line">
          <table class="grid-table">
            <thead><tr>
              <th>原币金额</th><th class="num">换算比率</th><th class="num">折算额</th>
              <th class="num">手续费</th><th class="num">实际入账</th><th class="num">余额</th>
            </tr></thead>
            <tbody>
              <tr v-for="r in lines.lines" :key="r.line">
                <td>{{ r.source }} {{ money(r.amount,r.source) }}<span v-if="r.ref" class="aux">{{ r.ref }}</span></td>
                <td class="num" :title="r.source_ref+' / '+r.target_ref">{{ r.rate }}</td>
                <td class="num">{{ money(r.cash,target) }}</td><td class="num">{{ money(r.fee,target) }}</td>
                <td class="num weight">{{ money(r.credited,target) }}</td><td class="num">{{ money(r.balance,target) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-if="lines.lines.length>1" class="row-wide wrap">
          <span v-for="s in lines.summary" :key="s.currency" class="gloss">
            {{ s.currency }}　{{ s.rows }} 笔　{{ money(s.amount,s.currency) }}　→　{{ money(s.credited,target) }} {{ target }}
          </span>
        </div>
      </template>
    </div>
    <template #leading>
      <button type="button" v-if="lines" class="btn-link" @click="save(lines)"><FileDown :size="16"/>导出明细</button>
    </template>
  </Modal>
</template>

<style scoped>
.conversion-input { display:grid; align-items:center; grid-template-columns:124px 1fr 1fr 36px; gap:8px }
.conversion-input>* { min-width:0 }
details>div { margin-top:12px }
summary { cursor:pointer }
.ribbon { background:var(--light); border-radius:8px }
@media (max-width:640px) {
  .conversion-input { grid-template-columns:122px 1fr 28px }
  .conversion-input input[type=text] { grid-column:1/3; grid-row:2 }
}
</style>
