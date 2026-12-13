<script setup lang="ts">
import { reactive } from 'vue'
import { issue } from '@/core/district'
import { useAction, notify } from '@/core/notices'
import { faces, position, type Box, type Floor } from '@/core/rail'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{box?:Box;floor?:Floor}>()
const emit=defineEmits<{close:[];save:[string]}>()
const {reason,working,perform}=useAction()
const old=props.box
const form=reactive({
  code:old?.code||'',name:old?.name||'',fixture:old?.fixture||'',face:old?.face||'shelf',
  cabinet:old?.cabinet??1,first:old?.first??1,channel:old?.channel??1,
  bundle:old?.bundle??4,workers:old?.workers??2,desk:old?.desk||'',
  printer:old?.printer||'SG/32',network:old?.network||'local',schedule:old?.schedule||'day',
  trace:!!old?.trace,signoff:!!old?.signoff,connected:old?!!old.connected:true,
  battery:old?.battery??15,install:!old,limit:'' as number|string,memo:'',
})
function fill(){
  const selected=Object.values(props.floor?.aisles||{}).flat().find(f=>f.code===form.fixture)
  if(selected&&!form.name)form.name=selected.name
  if(selected&&!form.code)form.code=selected.code
}
function save(){
  perform(async()=>{
    const path=old?'rail/panels/'+old.code+'/settings':'rail/panels'
    const box=await issue<Box>(path,{
      ...form,desk:form.desk||null,fixture:form.fixture||null,install:!!form.fixture&&form.install,
    })
    notify(old?'已调整控制盒':'货架已接入',box.code+' · 在用 '+box.connected_labels+' 个签位')
    emit('save',box.code)
  },true)
}
</script>

<template>
  <Modal size="lg" :title="old?'调整控制盒':'接入货架'" subtitle="夹条按架号和排内位置编号"
    :submit="old?'保存调整':'确认接入'" :pending="working" :error="reason" @submit="save" @close="emit('close')">
    <div class="stack">
      <div class="form-grid three">
        <label class="field"><span>对应楼面</span>
          <select v-model="form.fixture" @change="fill">
            <option value="">独立货架</option>
            <optgroup v-for="(items,k) in floor?.aisles" :key="k" :label="String(k)">
              <option v-for="r in items" :key="r.code" :value="r.code">{{r.code}} · {{r.name}}</option>
            </optgroup>
          </select>
        </label>
        <label class="field"><span class="required">控制盒编号</span>
          <input v-model.trim="form.code" :disabled="!!old" required placeholder="如 FV">
        </label>
        <label class="field"><span class="required">货架名称</span><input v-model.trim="form.name" required></label>
        <label class="field"><span>架号</span>
          <input type="number" v-model.number="form.cabinet" min="0" max="655" required>
        </label>
        <label class="field"><span>起始位置 · {{position(form.cabinet*100+form.first)}}</span>
          <input type="number" v-model.number="form.first" min="1" max="99" required>
        </label>
        <label class="field"><span>夹条型号</span>
          <select v-model="form.face">
            <option v-for="(name,k) in faces" :key="k" :value="k">{{name}}</option>
          </select>
        </label>
        <template v-if="form.fixture&&!old">
          <label class="field-inline span-2"><input type="checkbox" v-model="form.install">按陈列顺序接入现有商品</label>
          <label v-if="form.install" class="field"><span>首批接入数量</span>
            <input type="number" min="1" v-model.number="form.limit" placeholder="全部">
          </label>
        </template>
      </div>
      <h3>收发设置</h3>
      <div class="form-grid three">
        <label class="field"><span>通道号</span><input type="number" v-model.number="form.channel" min="1" required></label>
        <label class="field"><span>每排张数</span><input type="number" v-model.number="form.bundle" min="1" required></label>
        <label class="field"><span>并行发排</span>
          <select v-model="form.workers"><option v-for="n in 4" :key="n" :value="n">{{n}} 路</option></select>
        </label>
        <label class="field"><span>领册柜号</span><input v-model.trim="form.desk" placeholder="空白按本店价目"></label>
        <label class="field"><span>制卡机或秤号</span><input v-model.trim="form.printer"></label>
        <label class="field"><span>电量提示线（%）</span>
          <input type="number" v-model.number="form.battery" min="0" max="100" required>
        </label>
        <label class="field-inline"><input type="checkbox" v-model="form.trace">逐行校样</label>
        <label class="field-inline"><input type="checkbox" v-model="form.signoff">暂留回条</label>
        <label v-if="old" class="field-inline"><input type="checkbox" v-model="form.connected">接通控制盒</label>
        <label v-if="old" class="field span-all"><span>调整说明</span>
          <input v-model.trim="form.memo" placeholder="原有签位保留，可在签位表单独变更或按陈列重接">
        </label>
      </div>
    </div>
  </Modal>
</template>
