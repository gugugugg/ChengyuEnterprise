<script setup lang="ts">
import { computed } from 'vue'
import { FileClock, Pause, Play, Send } from 'lucide-vue-next'
import { numeric, stamp } from '@/core/format'
import { books, components, type Book, type Handoff, type Pending, type Stream } from '@/core/district'
import StateTag from '@/shared/StateTag.vue'

const props=defineProps<{ document:Handoff; pending?:Pending; working?:boolean }>()
defineEmits<{ adjust:[book:Stream]; inspect:[book:Book]; transmit:[book:Book] }>()

const rows=computed(()=>props.document.books.map(s=>{
  const descriptor=books.find(b=>b.code===s.book)!
  const pending=props.pending?.items.find(i=>i.book===s.book)
  const total=props.document.entries.filter(e=>e.book===s.book).reduce((n,r)=>n+r.records,0)
  const posted=components(props.document,s.book,'posted')
  const held=components(props.document,s.book,'held')
  const ratio=total ? posted/total : 0
  return {s,descriptor,pending,total,posted,ratio,held}
}))
const active=computed(()=>!['draft','retired','paused'].includes(props.document.state))
</script>

<template>
  <div class="surface">
    <div class="desk-title">
      <h2><FileClock :size="18" />分册递送</h2>
      <span class="gloss">核签数含本期全部批次</span>
    </div>
    <div class="grid-wrap">
      <table class="grid-table">
        <thead>
          <tr>
            <th>业务册</th><th class="num">期初</th><th class="num">待采集</th>
            <th>已入账 / 已采集</th><th class="num">签至页</th><th>上次采集</th><th class="right">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="{s,descriptor,pending,total,posted,ratio,held} in rows" :key="s.book">
            <td>
              <button class="row-tight btn-link nowrap" @click="$emit('inspect',s.book)">
                <component :is="descriptor.icon" :size="16" />{{s.title}}
              </button>
              <StateTag v-if="s.state==='paused'" label="已暂停" tone="orange" />
              <span v-else class="aux">{{descriptor.scope}}</span>
            </td>
            <td class="num">{{numeric(s.baseline)}}</td>
            <td :class="['num', {warning: pending?.changes}]">{{numeric(pending?.changes)}}</td>
            <td>
              <div class="meter">
                <div class="row-between">
                  <span class="nowrap">{{numeric(posted)}} <span class="subtle">/ {{numeric(total)}}</span></span>
                  <small v-if="held" class="warning">{{held}} 暂挂</small>
                  <small v-else-if="total" class="accent">{{Math.floor(100*ratio)}}%</small>
                </div>
                <div class="turnover-line"><i :style="{width:ratio*100+'%'}" /></div>
              </div>
            </td>
            <td class="num">{{numeric(s.signed_through)}}</td>
            <td class="nowrap body-small">{{stamp(s.collected_at)}}</td>
            <td><div class="row-buttons">
              <button class="btn-icon" v-if="active" :disabled="working" :title="s.state==='paused'?'恢复采集':'暂停采集'"
                @click="$emit('adjust',s)"><component :is="s.state==='paused'?Play:Pause" :size="15" /></button>
              <button class="btn btn-small" :disabled="!active || s.state!=='open' || working" @click="$emit('transmit',s.book)">
                <Send :size="14" />递送
              </button>
            </div></td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style scoped>
.meter { min-width: 125px; max-width: 225px; padding: 5px 0 }
.meter .turnover-line { margin-top: 6px; height: 5px }
.meter small { font-family: var(--font-number) }
</style>
