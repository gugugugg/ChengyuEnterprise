<script setup lang="ts">
import { ref } from 'vue'
import { today } from '@/core/station'
import { issue } from '@/core/district'
import { numberTypes, type Alias, type Dossier } from '@/core/register'
import { notify, useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{data:Dossier;ending?:Alias}>()
const emit=defineEmits<{done:[];close:[]}>()
const {working,reason,perform}=useAction()
const code=ref('')
const channel=ref(({item:'package',member:'card',vendor:'account',campaign:'local'} as Record<string,string>)[props.data.family])
const starts=ref(today.value)
const ends=ref(props.ending?.ends||(props.ending?today.value:''))
const factor=ref(1)
function register() {
  perform(async()=>{
    if(props.ending){
      await issue('register/aliases/'+props.ending.assignment+'/end',{ends:ends.value})
      notify('已更新最后使用日',props.ending.display_text+' · '+ends.value)
    }else{
      await issue('register/objects/'+props.data.object_id+'/aliases',{
        code:code.value,channel:channel.value,starts:starts.value,ends:ends.value||undefined,factor:factor.value,
      })
      notify('对照号已核发',code.value+' → '+props.data.local_no)
    }
    emit('done')
  },true)
}
</script>

<template>
  <Modal :title="ending?'登记最后使用日':'添加对照号'" :subtitle="data.title+' · '+data.local_no"
    :submit="ending?'登记截止':'核发对照号'" :error="reason" :pending="working" @close="emit('close')" @submit="register">
    <div class="stack">
      <p v-if="ending" class="gloss">{{numberTypes[ending.channel]||ending.channel}}　{{ending.display_text}}　{{ending.starts}} 启用</p>
      <template v-else>
        <div class="form-grid">
          <label class="field"><span>号码类别</span><select v-model="channel" required>
            <option v-for="(title,k) in numberTypes" :key="k" :value="k">{{title}}</option>
          </select></label>
          <label class="field"><span>每次扫描单位数</span><input v-model.number="factor" type="number" step="any" required></label>
        </div>
        <label class="field"><span>对照号</span><input v-model.trim="code" required></label>
        <label class="field"><span>起用日</span><input v-model="starts" type="date" required></label>
      </template>
      <label class="field"><span>最后使用日{{ending?'':'（长期有效可留空）'}}</span>
        <input v-model="ends" type="date" :required="!!ending" :min="ending?.starts||starts">
      </label>
      <p class="gloss">对照号变更随续页下发，柜组装订后取用。</p>
    </div>
  </Modal>
</template>
