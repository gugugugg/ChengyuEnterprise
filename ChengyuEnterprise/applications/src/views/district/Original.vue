<script setup lang="ts">
import { useRead } from '@/core/lists'
import { progress, current, pageTypes, volumes, type Envelope, type Notice } from '@/core/district'
import { stamp } from '@/core/format'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'
import SlipData from '@/shared/SlipData.vue'

const props=defineProps<{ run:string; seq:number }>()
defineEmits<{ close:[]; packet:[id:string]; supplement:[note:Notice] }>()
interface Page extends Notice {
  payload:Record<string,unknown>
  mail:Envelope[]
}
const {data,loading,error,refresh}=useRead<Page>(()=>'handoffs/'+props.run+'/notices/'+props.seq,current())
</script>

<template>
  <Modal title="交接原页" :subtitle="run+'　·　第 '+seq+' 页'" drawer size="md" @close="$emit('close')">
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div v-if="data" class="stack">
        <div class="row-between">
          <h2>{{pageTypes[data.kind]}} · {{data.ref}}</h2>
          <StateTag :value="data.state" :terms="progress" />
        </div>
        <p class="gloss">{{volumes[data.batch]}}　{{stamp(data.occurred)}}　递送 {{data.send_count}} 次</p>
        <p v-if="data.reason" class="attention-line warn">{{data.reason}}</p>
        <div v-if="data.mail.length" class="surface">
          <div v-for="packet of data.mail" :key="packet.id" class="body-line">
            <button class="stub-number" @click="$emit('packet',packet.id)">{{packet.id}}</button>
            <span class="gloss">{{packet.receipt||stamp(packet.created)}}</span>
            <StateTag :value="packet.state" :terms="progress" />
          </div>
        </div>
        <h3>本页原始记录</h3>
        <SlipData :data="data.payload" />
      </div>
    </AsyncState>
    <template #actions>
      <button class="btn" @click="$emit('close')">返回</button>
      <button v-if="data" class="btn-primary" @click="$emit('supplement',data)">补交原单</button>
    </template>
  </Modal>
</template>
