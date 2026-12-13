<script setup lang="ts">
import { computed } from 'vue'
import { numeric, stamp, qty, money, type Currency } from '@/core/format'
import { currency as current } from '@/core/station'

type Document = Record<string,unknown>
const props=defineProps<{ data:Document; fields?:Record<string,string>; unit?:Currency }>()
const registry:Record<string,string> = {
  id:'编号', name:'名称', code:'代码', sku:'货号', category:'品类', unit:'单位', barcode:'条码', bin:'货位',
  ticket_id:'小票', order_id:'原单', invoice:'发票', shift_id:'班次', sku_name:'商品', position:'序号',
  store_id:'门店', member_id:'会员', sale_store:'原店', operator:'经办', mobile:'手机', warehouse_id:'仓库',
  ref:'凭据', reference:'业务流水', account:'科目', account_name:'科目名', dimension:'辅助核算', counterpart:'往来单位',
  business_date:'营业日', created_at:'登记时间', updated_at:'更新于', modified_at:'变动时间', recorded_at:'入账时间',
  status:'状态', state:'环节', kind:'业务', memo:'备注', source:'来源', origin:'制单', title:'标题', notes:'说明',
  lines:'业务行', payments:'收付款', methods:'原路', items:'明细', trace:'批次', details:'详情', rows:'货品',
  qty_milli:'数量', on_hand_milli:'现存', reserved_milli:'预占', blocked_milli:'冻结', returned_milli:'退回量',
  available_milli:'可用量', delta_milli:'增减量', balance_milli:'结余量', lot_id:'货批编号', batch:'批号', expires:'到期日',
  delta:'变动', balance:'结余', level:'级别', tier:'会籍', points:'积分', lifetime_visits:'累计到店', lifetime_spend:'累计消费',
  price:'售价', gross:'原价', discount:'让利', net:'实收', cost:'成本', refunded:'已退', returned_amount:'退回金额',
  reason:'原因', change:'找零', tax:'税额', ex_tax:'未税金额', tax_bp:'税率‱', amount:'金额', method:'渠道',
  currency:'币种', total:'合计', debit:'借方', credit:'贷方', voucher:'凭证', action:'动作', description:'说明',
  original_position:'原行号', disposition:'实物去向', movement:'收发单', paid_at:'付款时间', members:'账户数',
  counts:'来源数', proof:'依据', local:'门店凭单', regional:'区域存根', original:'比较记录', content:'正文',
  booking:'记账', issuer:'开单人', approved_by:'核准人', approved_at:'核准时间', location:'位置', phone:'电话',
}
const amountKeys=new Set(['price','gross','discount','net','cost','refunded','returned_amount','change','tax',
  'ex_tax','amount','debit','credit','total','lifetime_spend','payable','fees','commission','balance_value'])
const raw=computed(()=>Object.entries(props.data).filter(([,v])=>v!==null && v!=='' && v!==undefined))
const simple=computed(()=>raw.value.filter(([,v])=>typeof v!=='object'))
const rest=computed(()=>raw.value.filter(([,v])=>typeof v==='object' && (!Array.isArray(v)||v.length)))
function title(key:string) { return props.fields?.[key] || registry[key] || key }
function format(key:string,value:unknown):string {
  if (value==null || value==='') return '—'
  if (typeof value==='boolean') return value?'是':'否'
  if (typeof value==='number') {
    if (key.endsWith('_milli')) return qty(value)
    if (amountKeys.has(key)) return money(value,props.unit || current.value)
    return numeric(value)
  }
  if (typeof value==='string' && key.endsWith('_at')) return stamp(value)
  if (Array.isArray(value)) return value.map(n=>format(key,n)).join(' · ')
  if (typeof value==='object') return Object.entries(value).map(([k,v])=>title(k)+' '+format(k,v)).join('，')
  return String(value)
}
function records(value:unknown):value is Document[] {
  return Array.isArray(value) && value.every(row=>row && typeof row==='object' && !Array.isArray(row))
}
function columns(rows:Document[]) {
  return Array.from(new Set(rows.flatMap(r=>Object.keys(r))))
    .filter(k=>rows.some(r=>r[k]!=null && r[k]!==''))
}
</script>

<template>
  <div class="stack">
    <dl v-if="simple.length" class="slip-rows">
      <template v-for="[key,value] in simple" :key="key">
        <dt>{{title(key)}}</dt><dd>{{format(key,value)}}</dd>
      </template>
    </dl>
    <details v-for="[key,value] in rest" :key="key" class="record">
      <summary>{{title(key)}} <span v-if="Array.isArray(value)" class="subtle"> · {{value.length}}</span></summary>
      <div v-if="records(value)" class="grid-wrap line">
        <table class="grid-table small">
          <thead><tr><th v-for="field in columns(value)" :key="field">{{title(field)}}</th></tr></thead>
          <tbody><tr v-for="(row,index) in value" :key="index">
            <td v-for="field in columns(value)" :key="field" :class="{num:typeof row[field]==='number'}">
              {{format(field,row[field])}}
            </td>
          </tr></tbody>
        </table>
      </div>
      <p v-else-if="Array.isArray(value)" class="subtle wrap-any">{{format(key,value)}}</p>
      <SlipData v-else :data="value as Document" :unit="unit" :fields="fields" />
    </details>
  </div>
</template>

<style scoped>
.record { min-width: 0 }
.record > summary { cursor: pointer; font-weight: var(--medium); color: var(--port); padding-bottom: 10px }
td { max-width: 380px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis }
</style>
