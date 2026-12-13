<script setup lang="ts">
import { computed,reactive,ref,toRaw } from 'vue'
import { hardware,deviceStates,scaleCodes,type Device } from '@/core/equipment'
import { stamp } from '@/core/format'
import { notify,useAction } from '@/core/notices'
import { payments } from '@/core/labels'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{device:Device}>()
const emit=defineEmits<{close:[];changed:[]}>()
const {device}=props
const editor=reactive({model:device.model,port:device.port,name:device.name,profile:structuredClone(toRaw(device.profile))})
const next=reactive({model:'',serial:'',reason:''})
const state=ref(device.status)
const tab=ref('configure')
const captions:Record<string,string>={configure:'保存配置',status:'变更状态',replace:'确认换机'}
const fields:Record<string,string>={
  width:'纸面列数',encoding:'字库编码',feed_mm:'走纸长度（毫米）',line_mm:'行距（毫米）',copies:'默认份数',
  cut:'自动切纸',logo:'抬头标识',notify_drawer:'通知钱箱',
  rounding:'分度值（克）',capacity:'最大载重（克）',offset:'读数修正（克）',mode:'条码模式',
  tare_grams:'默认皮重（克）',unit:'称重单位',idle_seconds:'空闲超时（秒）',
  prefix:'码前缀',suffix:'码后缀',repeat:'连续识别',beep:'扫码提示音',start:'触发方式',normalize:'字母格式',
  methods:'允许收款',settle_hour:'结算时点',merchant:'商户编号',auto_settle:'自动结算',receipt:'输出签购联',network:'通道',
}
const options:Record<string,Record<string,string>>={
  encoding:{'utf-8':'UTF-8',gbk:'GBK',cp932:'日文 CP932'},
  normalize:{upper:'转为大写',raw:'原样保留'},
  mode:scaleCodes,
  repeat:{add:'累加数量',single:'单次识别'},
  start:{trigger:'按键触发',auto:'自动感应'},
  network:{direct:'直联',store:'门店网络'},
}
const states=computed(()=>['ready','maintenance','busy','offline',...(device.kind==='printer'?['paper_out']:[])])
const {perform,working,reason}=useAction()
function commit() {
  perform(async()=>{
    const body=tab.value==='configure'?editor:tab.value==='replace'?next:{status:state.value}
    const updated=await hardware(device.id,tab.value,body)
    notify('设备已更新',updated.name+' · '+updated.serial)
    emit('changed')
    emit('close')
  },true)
}
</script>

<template>
  <Modal :title="device.name" :subtitle="device.id+'　·　'+device.serial" :submit="captions[tab]" :error="reason" :pending="working" @close="emit('close')" @submit="commit">
    <div class="stack-wide">
      <div class="tabs compact">
        <button type="button" :aria-pressed="tab==='configure'" @click="tab='configure'">设备参数</button>
        <button type="button" :aria-pressed="tab==='status'" @click="tab='status'">切换状态</button>
        <button type="button" :aria-pressed="tab==='replace'" @click="tab='replace'">更换设备</button>
      </div>
      <template v-if="tab==='configure'">
        <div class="form-grid">
          <label class="field span-all">设备名称<input v-model.trim="editor.name" required></label>
          <label class="field">型号<input v-model.trim="editor.model" required></label>
          <label class="field">端口<input v-model.trim="editor.port" required></label>
        </div>
        <div class="form-grid">
          <template v-for="(v,k) in editor.profile" :key="k">
            <div v-if="Array.isArray(v)" class="field">
              {{ fields[k] }}
              <div class="row-wide">
                <label v-for="m in ['card','wallet']" :key="m" class="field-inline"><input type="checkbox" v-model="editor.profile[k]" :value="m">{{ payments[m] }}</label>
              </div>
            </div>
            <label v-else-if="typeof v==='boolean'" class="field-inline"><input type="checkbox" v-model="editor.profile[k]">{{ fields[k] }}</label>
            <label v-else class="field">{{ fields[k]||k }}
              <select v-if="options[k]" v-model="editor.profile[k]">
                <option v-for="(name,value) in options[k]" :key="value" :value="value">{{ name }}</option>
              </select>
              <input v-else-if="typeof v==='number'" type="number" v-model.number="editor.profile[k]" required :min="k==='offset'?undefined:['capacity','width','line_mm','copies','rounding'].includes(k)?1:0">
              <input v-else v-model="editor.profile[k]" :type="k==='settle_hour'?'time':'text'">
            </label>
          </template>
        </div>
      </template>
      <template v-else-if="tab==='status'">
        <p>当前状态　<strong>{{ deviceStates[device.status]?.[0] }}</strong></p>
        <label class="field">调整为
          <select v-model="state"><option v-for="s in states" :key="s" :value="s">{{ deviceStates[s][0] }}</option></select>
        </label>
      </template>
      <template v-else>
        <p>原设备　{{ device.model }}　·　登记于 {{ stamp(device.registered_at) }}</p>
        <label class="field">新型号<input v-model.trim="next.model" required></label>
        <label class="field">新序列号<input v-model.trim="next.serial" required></label>
        <label class="field">更换原因<textarea v-model.trim="next.reason" required rows="2"/></label>
      </template>
      <small class="subtle">上次调整　{{ stamp(device.updated_at) }}</small>
    </div>
  </Modal>
</template>
