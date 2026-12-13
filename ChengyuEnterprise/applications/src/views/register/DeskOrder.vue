<script setup lang="ts">
import { ref } from 'vue'
import { desks } from '@/core/editions'
import { subjects } from '@/core/register'
import { issue } from '@/core/district'
import { numeric } from '@/core/format'
import { shop } from '@/core/station'
import { notify, useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{desk:string;family:string;register?:boolean;rename?:string}>()
const emit=defineEmits<{close:[];done:[desk:string,family:string,key?:string]}>()
const {working,reason,perform}=useAction()
const desk=ref(props.desk||'front')
const family=ref(props.family)
const title=ref(props.rename||'')
const note=ref('')
const size=ref(500)
const full=ref(false)
const split=ref(false)
type Arrival={id?:string;state:string;count?:number;entries?:number}
function send(){
  perform(async()=>{
    const contact={desk:desk.value,family:family.value,title:title.value||undefined}
    if(props.register||split.value)await issue('editions/desks',contact)
    if(props.register){
      notify('已登记领用桌',contact.desk+' · '+subjects[contact.family])
      emit('done',contact.desk,contact.family)
      return
    }
    const pack=await issue<Arrival>('editions/'+(split.value?'packs':'update'),{
      ...contact,part_size:size.value,full:full.value,note:note.value,
    })
    if(pack.state==='current')notify('本柜组已领至最新',contact.desk)
    else notify(split.value?'已登记领册':'已更新本柜资料',numeric(pack.entries??pack.count)+' 行 · '+pack.id)
    emit('done',contact.desk,contact.family,pack.id)
  },true)
}
</script>

<template>
  <Modal :title="register?'登记领用桌':'领取资料'" :subtitle="shop.name"
    :submit="register?'登记领用':split?'先领册':'领取并装订'"
    :pending="working" :error="reason" @close="emit('close')" @submit="send">
    <div class="stack">
      <div class="form-grid">
        <label class="field"><span>柜组桌号</span>
          <input list="registered-desks" v-model.trim="desk" required>
          <datalist id="registered-desks">
            <option v-for="(name,key) in desks" :key="key" :value="key">{{name}}</option>
          </datalist>
        </label>
        <label class="field"><span>资料类别</span><select v-model="family">
          <option v-for="(name,key) in subjects" :key="key" :value="key">{{name}}</option>
        </select></label>
      </div>
      <label class="field"><span>{{register?'桌名':'资料题名'}}</span><input v-model.trim="title" placeholder="随桌号和类别填写"></label>
      <template v-if="!register">
        <div class="form-grid">
          <label class="field"><span>领用方式</span><select v-model="full">
            <option :value="false">续页</option><option :value="true">整册</option>
          </select></label>
          <label class="field"><span>每卷行数</span><input v-model.number="size" type="number" min="1" required></label>
        </div>
        <label class="field"><span>领用备注</span><input v-model.trim="note"></label>
        <label class="row-tight"><input type="checkbox" v-model="split">分步办理收件、装订与签收</label>
        <p class="gloss">{{full?'将重新装订本类全部资料。':'领取中心已核发、本柜尚未签收的变动。'}}
          {{split?'登记后可按卷点收。':'首次领用将同时登记桌号。'}}</p>
      </template>
    </div>
  </Modal>
</template>
