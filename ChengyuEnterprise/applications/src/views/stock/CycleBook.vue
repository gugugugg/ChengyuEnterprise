<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { Download, Printer, RefreshCw, Save } from 'lucide-vue-next'
import { useAction, notify } from '@/core/notices'
import { doc, post } from '@/core/rpc'
import { depot, depotCurrency, operator } from '@/core/station'
import { useRead } from '@/core/lists'
import { useRows, contains } from '@/core/slice'
import { milli, money, qty, quantityInput, quantitySign, stamp } from '@/core/format'
import Modal from '@/shared/Modal.vue'
import Ask from '@/shared/Ask.vue'
import StateTag from '@/shared/StateTag.vue'
import SearchInput from '@/shared/SearchInput.vue'
import Pager from '@/shared/Pager.vue'
import AsyncState from '@/shared/AsyncState.vue'
import { depotForm } from './stock'
import {
  cycleStates, cycleTypes, exportCycle, printCycle, scopeName,
  type Count, type Cycle, type CycleLine,
} from './cycle'

interface Draft {value:string;note:string}
type Action = 'abandon'|'review'|'close'|'dismiss'|'fill'
const props = defineProps<{id:string}>()
const emit = defineEmits<{close:[];changed:[]}>()
const {perform,reason,working} = useAction()
const {data:form,refresh,error,loading} = useRead<Cycle>(doc('cycles',props.id))
const question = ref<Action>()
const mode = computed(() => form.value?.status)
const checking = computed(() => mode.value==='checking')
const blind = computed(() => mode.value==='counting' && form.value?.kind==='blind')
const editable = computed(() => checking.value || mode.value==='counting')
const dirty = reactive(new Map<string,Draft>())
const query = ref('')
const filter = ref('')
const visible = computed(() => (form.value?.lines || []).filter(row => {
  if (!contains(query.value,row.name,row.barcode,row.sku,row.bin)) return false
  switch (filter.value) {
    case 'pending': return row.actual_milli===null
    case 'changed': return row.book_milli !== row.current_milli
    case 'discrepancy': return !!row.discrepancy_milli
    case 'review': return !!row.discrepancy_milli && row.recount_milli===null
    case 'dirty': return dirty.has(row.sku)
    default: return true
  }
}))
const {page,size,count,portion,locate} = useRows(visible)
const focusedLine = ref('')
const inputs = ref<HTMLElement>()
const questions = computed(() => ({
  abandon:{title:'取消盘点单',submit:'确认取消',text:'已录数量保留为历史记录，本单不再调整库存。'},
  review:{title:'转入复盘',submit:'开始复盘',text:'初盘记录将保留。可按盘差筛选需要复点的商品。'},
  close:{title:'确认过账',submit:'确认过账',text:'将按最后确认的盘点数量变更库存。请确认盘点期间的出入库已核对。'},
  dismiss:{title:'放弃未保存的修改',submit:'放弃修改',text:'当前有 '+dirty.size+' 行尚未登记，离开后会丢失这些修改。'},
  fill:{title:'填入本页账面数',submit:'填入数量',text:'只为本页还没登记的商品填入底表数，核实后再保存。'},
}))
watch([query,filter],()=>page.value=1)

function rowValue(r:CycleLine) {
  const initial = checking.value ? r.recount_milli : r.actual_milli
  return initial===null ? '' : quantityInput(initial)
}
function draft(r:CycleLine) {
  return dirty.get(r.sku) || {value:rowValue(r),note:r.memo||''}
}
function update(r:CycleLine, field:keyof Draft, value:string) {
  const item = {...draft(r),[field]:value}
  if (item.value===rowValue(r) && item.note===(r.memo||'')) dirty.delete(r.sku)
  else dirty.set(r.sku,item)
}
function fill() {
  for (const line of portion.value) {
    if (line.actual_milli===null && !draft(line).value) update(line,'value',quantityInput(line.book_milli))
  }
}
function difference(row:CycleLine) {
  const value = draft(row).value
  return value ? milli(value)-row.book_milli : row.discrepancy_milli
}
function selectCurrent(code:string) {
  const field = Array.from(inputs.value?.querySelectorAll<HTMLInputElement>('input[data-sku]')||[])
    .find(el=>el.dataset.sku===code)
  field?.focus()
  field?.select()
}
async function scan() {
  const key = query.value.trim().toUpperCase()
  const match = form.value?.lines.find(row=>row.sku===key||row.barcode===key)
  if (!match) return
  query.value = filter.value = ''
  await nextTick()
  locate(visible.value.indexOf(match))
  await nextTick()
  selectCurrent(match.sku)
}
async function next(row:CycleLine) {
  const index = visible.value.indexOf(row)+1
  const following = visible.value[index]
  if (!following) return
  locate(index)
  await nextTick()
  selectCurrent(following.sku)
}

function save() {
  perform(async () => {
    const lines: Count[] = []
    const stock = new Map(form.value!.lines.map(line=>[line.sku,line]))
    for (const [sku,row] of dirty) {
      const amount = Number(row.value)
      const item = stock.get(sku)!
      if (!row.value || !Number.isFinite(amount) || amount<0) throw new Error(item.name+' 请填写实盘数量')
      if (!item.weighted && !Number.isInteger(amount)) throw new Error(item.name+' 按整件盘点')
      lines.push({sku,count_milli:milli(amount),memo:row.note.trim()})
    }
    form.value = await post<Cycle>(doc('cycles',props.id,'count'),{...depotForm(),lines})
    dirty.clear()
    notify('已登记 '+lines.length+' 行盘点记录')
    emit('changed')
  },true)
}
async function confirm() {
  const op = question.value!
  if (op==='dismiss') return emit('close')
  if (op==='fill') return fill()
  await post(doc('cycles',props.id,op),depotForm())
  emit('changed')
  await refresh()
  query.value = filter.value = ''
}
function close() {
  if (dirty.size) question.value='dismiss'
  else emit('close')
}
function print() {
  perform(()=>printCycle(form.value!),true)
}
</script>

<template>
  <Modal
    drawer size="xl" :title="form?.title || '盘点单'" :subtitle="depot.name+' · '+id"
    :pending="working" :error="reason" @close="close"
  >
    <template #extra>
      <button class="btn-icon" :disabled="!form || !!dirty.size" title="刷新" @click="refresh"><RefreshCw :size="16"/></button>
      <button class="btn-icon" :disabled="!form || !!dirty.size" title="按货区打印盘点表" @click="print"><Printer :size="17"/></button>
    </template>
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div class="stack-wide" v-if="form">
        <div class="row-between wrap">
          <div class="row wrap">
            <StateTag :value="form.status" :terms="cycleStates"/>
            <span>{{ cycleTypes[form.kind] }} · {{ scopeName(form.scope) }}</span>
          </div>
          <span class="gloss">{{ form.operator }} 于 {{ stamp(form.opened_at) }} 发起</span>
        </div>
        <dl class="ribbon summary">
          <div><dt>初盘进度</dt><dd>{{ form.summary.completed }} / {{ form.summary.count }}</dd></div>
          <div><dt>未盘</dt><dd>{{ form.summary.pending }}</dd></div>
          <template v-if="!blind">
            <div><dt>盘差品种</dt><dd>{{ form.summary.discrepancies }}</dd></div>
            <div><dt>净差额 · {{ depotCurrency }}</dt><dd>{{ money(form.summary.variance,depotCurrency) }}</dd></div>
          </template>
        </dl>
        <div class="tools compact">
          <SearchInput v-model="query" placeholder="扫码、商品、货位、货号" @submit="scan"/>
          <select v-model="filter" aria-label="登记情况">
            <option value="">全部商品</option>
            <option v-if="!checking" value="pending">初盘未录</option>
            <option v-if="!blind" value="discrepancy">有盘差</option>
            <option v-if="checking" value="review">盘差未复核</option>
            <option v-if="!blind && editable" value="changed">盘中有变动</option>
            <option v-if="editable" value="dirty">本次修改</option>
          </select>
          <button
            v-if="mode==='counting' && !blind" class="btn btn-small" :disabled="!portion.length"
            @click="question='fill'"
          >本页按账面填入</button>
          <button class="btn-link push" :disabled="!count || !!dirty.size" @click="exportCycle(form,visible)">
            <Download :size="15"/>导出当前范围
          </button>
        </div>
        <div>
          <div v-if="!count" class="empty-state">当前条件下没有商品</div>
          <div v-else class="grid-wrap line" ref="inputs">
            <table class="grid-table small">
              <thead>
                <tr>
                  <th>货位 / 商品</th>
                  <th v-if="!blind" class="num">底表</th>
                  <th v-if="!blind && editable" class="num">现账面</th>
                  <th v-if="checking || !editable" class="num">初盘</th>
                  <th v-if="editable">{{ checking?'复盘数':'初盘数' }}</th>
                  <th v-else class="num">复盘</th>
                  <th v-if="!blind" class="num">盘差</th>
                  <th>备注</th><th>经办</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="r in portion" :key="r.sku"
                  :class="{selected:focusedLine===r.sku || dirty.has(r.sku)}"
                >
                  <td>
                    <div class="main-item">{{ r.name }}</div>
                    <span class="aux">{{ r.bin }} · {{ r.sku }} · {{ r.unit }}</span>
                  </td>
                  <td v-if="!blind" class="num">{{ qty(r.book_milli) }}</td>
                  <td v-if="!blind && editable" class="num" :class="{warning:r.book_milli!==r.current_milli}">{{ qty(r.current_milli) }}</td>
                  <td v-if="checking || !editable" class="num">{{ qty(r.actual_milli) }}</td>
                  <td v-if="editable">
                    <input
                      :value="draft(r).value" class="qty-field" type="number" min="0" :step="r.weighted ? .001 : 1"
                      :data-sku="r.sku" :aria-label="r.sku+(checking?'复盘':'初盘')" placeholder="未录"
                      :disabled="working"
                      @input="update(r,'value',($event.target as HTMLInputElement).value)"
                      @focus="focusedLine=r.sku" @blur="focusedLine=''" @keydown.enter.prevent="next(r)"
                    >
                  </td>
                  <td v-else class="num">{{ qty(r.recount_milli) }}</td>
                  <td v-if="!blind" class="num" :class="{warning:difference(r)}">
                    {{ difference(r)===null?'—':quantitySign(difference(r)!) }}
                  </td>
                  <td class="memo">
                    <input
                      v-if="editable" class="text-field" :aria-label="r.sku+'备注'" :value="draft(r).note"
                      :disabled="working" @input="update(r,'note',($event.target as HTMLInputElement).value)"
                    >
                    <span v-else>{{ r.memo || '—' }}</span>
                  </td>
                  <td class="nowrap">{{ r.second_by || r.first_by || '—' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <Pager v-if="count" v-model="page" v-model:size="size" :total="count"/>
        </div>
        <p v-if="form.closed_at" class="gloss">{{ form.signed_by }} 于 {{ stamp(form.closed_at) }} 结束盘点</p>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="form && editable">
        <button class="btn-link danger" :disabled="working || !!dirty.size" @click="question='abandon'">取消盘点</button>
        <span class="grow"/>
        <span class="gloss">{{ operator }} · {{ dirty.size }} 行未保存</span>
        <button v-if="dirty.size" class="btn-primary" :disabled="working" @click="save"><Save :size="16"/>保存登记</button>
        <template v-else>
          <button v-if="!checking" class="btn" :disabled="!!form.summary.pending || working" @click="question='review'">转复盘</button>
          <button class="btn-primary" :disabled="!!form.summary.pending || working" @click="question='close'">差异过账</button>
        </template>
      </template>
      <button v-else class="btn" @click="close">关闭</button>
    </template>
  </Modal>
  <Ask
    v-if="question && form" :title="questions[question].title" :submit="questions[question].submit"
    :subtitle="form.title" :danger="question==='dismiss'||question==='abandon'"
    :operation="confirm" @close="question=undefined"
  >
    <p>{{ questions[question].text }}</p>
    <dl v-if="question==='close'" class="detail-grid">
      <div><dt>盘盈金额</dt><dd>{{ money(form.summary.over,depotCurrency,true) }}</dd></div>
      <div><dt>盘亏金额</dt><dd>{{ money(form.summary.under,depotCurrency,true) }}</dd></div>
      <div><dt>差异品种</dt><dd>{{ form.summary.discrepancies }}</dd></div>
      <div><dt>签字人</dt><dd>{{ operator }}</dd></div>
    </dl>
  </Ask>
</template>

<style scoped>
.summary { background: var(--light); border-radius: var(--small) }
.grid-wrap { max-height: 55vh }
</style>
