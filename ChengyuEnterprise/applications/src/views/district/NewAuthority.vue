<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ChevronDown, ChevronUp } from 'lucide-vue-next'
import { current, issue, bookName, books, type Run, type Handoff } from '@/core/district'
import { editChair, routeNames, seatPayload, type DraftChair, type Notice } from '@/core/agency'
import { operator, currency, today, shop, storeShort } from '@/core/station'
import { useAction, notify } from '@/core/notices'
import { useList, useRead } from '@/core/lists'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import ChairFields from './ChairFields.vue'

const props=defineProps<{run?:string}>()
const emit=defineEmits<{created:[item:Notice];close:[]}>()
const {working,reason,perform}=useAction()
const register=useList<Run>('handoffs',current(),{size:100})
const source=ref(props.run||'')
const forms=computed(()=>register.items.value.filter(r=>!['draft','retired'].includes(r.state)))
const {data:period,loading,error,refresh}=useRead<Handoff>(()=>source.value?'handoffs/'+source.value:'',current())
const label=ref(storeShort(shop.value)+'营业委托')
const contact=ref('')
const effective=ref(today.value)
const until=ref('')
const note=ref('')
const chairs=ref<DraftChair[]>([])
const selected=ref('')
const included=computed(()=>chairs.value.filter(x=>x.active))
const details=computed(()=>included.value.map(c=>bookName(c.book)).join('、'))

watch(forms,rows=>{
  if (!source.value) source.value=rows[0]?.id||''
})
watch(period,record=>{
  chairs.value=record?.books.map(r=>editChair({
    book:r.book,office:books.find(x=>x.code===r.book)?.receiving,
    clerk:record.owner||operator.value,
  },currency.value))||[]
  selected.value=chairs.value[0]?.book||''
})
function create() {
  perform(async()=>{
    const notice=await issue<Notice>('handoffs/'+source.value+'/delegate',{
      label:label.value,effective:effective.value,valid_until:until.value||undefined,
      note:note.value,contact:contact.value,
      items:included.value.map(s=>seatPayload(s,currency.value)),
    })
    notify('通知已拟好','签发后按选定日期启用')
    emit('created',notice)
  },true)
}
</script>

<template>
  <Modal title="拟主办通知" :subtitle="shop.name" size="lg" submit="保存待签稿" :pending="working"
      :error="reason" :disabled="!included.length" @close="emit('close')" @submit="create">
    <AsyncState :loading="register.loading.value" :error="register.error.value"
        :empty="!forms.length" label="本店还没有可委托的营业册" hint="请先为本店登记营业交接并开账。" @retry="register.refresh">
      <div class="stack">
        <div class="form-grid">
          <label class="field">
            <span>交接期</span>
            <select required v-model="source">
              <option v-for="row in forms" :key="row.id" :value="row.id">{{row.label}} · {{row.id}}</option>
            </select>
          </label>
          <label class="field"><span>通知标题</span><input v-model.trim="label" required></label>
          <label class="field"><span>生效日</span><input v-model="effective" type="date" required></label>
          <label class="field"><span>截止日（可留空）</span><input v-model="until" :min="effective" type="date"></label>
        </div>
        <AsyncState :loading="loading" :error="error" @retry="refresh">
          <p v-if="period?.last_check" class="gloss">所附会核底稿 {{period.last_check}}</p>
          <div class="surface">
            <template v-for="(chair,i) of chairs" :key="chair.book">
              <div class="body-line">
                <label class="row-tight">
                  <input type="checkbox" v-model="chair.active" @change="selected=chair.active?chair.book:''">
                  <strong>{{bookName(chair.book)}}</strong>
                </label>
                <button type="button" class="btn-link" :disabled="!chair.active" :aria-expanded="selected===chair.book"
                    @click="selected=selected===chair.book?'':chair.book">
                  {{chair.active?[chair.office,chair.clerk,routeNames[chair.mode][0]].join(' · '):'不委托'}}
                  <ChevronUp v-if="selected===chair.book" :size="16"/><ChevronDown v-else :size="16"/>
                </button>
              </div>
              <div class="fields" v-if="chair.active&&selected===chair.book">
                <ChairFields :unit="currency" v-model="chairs[i]"/>
              </div>
            </template>
          </div>
        </AsyncState>
        <div class="form-grid">
          <label class="field"><span>值班电话</span><input v-model.trim="contact" type="tel"></label>
          <label class="field"><span>办理说明</span><input v-model.trim="note"></label>
        </div>
        <p class="attention-line">{{details?'本次拟委托'+details:'请选择业务册'}}。签发后，已转区域主办的账簿按通知办理。</p>
      </div>
    </AsyncState>
  </Modal>
</template>

<style scoped>
.fields { padding: 2px var(--space) var(--space) }
</style>
