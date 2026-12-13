<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRead } from '@/core/lists'
import { useRows, contains } from '@/core/slice'
import { current } from '@/core/district'
import { motion, type Changes, type Evidence } from '@/core/proof'
import AsyncState from '@/shared/AsyncState.vue'
import SearchInput from '@/shared/SearchInput.vue'
import Pager from '@/shared/Pager.vue'
import StateTag from '@/shared/StateTag.vue'
import Once from './Once.vue'

const props=defineProps<{ comparison:string }>()
const emit=defineEmits<{ visit:[id:string]; case:[id:string] }>()
const {data,loading,error,refresh}=useRead<Changes>(()=>'balance/'+props.comparison+'/movements',current())
const keyword=ref('')
const status=ref('')
const currentRow=ref<Evidence>()
const matches=computed(()=>data.value?.items.filter(r=>
  (!status.value||r.status===status.value)&&contains(keyword.value,r.key,r.current?.heading,r.previous?.heading)
)||[])
const {page,size,portion,count}=useRows(matches)
</script>

<template>
  <AsyncState :loading="loading" :error="error" @retry="refresh">
    <div v-if="data" class="stack">
      <div class="tools">
        <div class="office-submenu">
          <div class="segments">
            <button :aria-pressed="status===''" @click="status=''">本次全部</button>
            <button v-for="([title],name) in motion" :key="name" :aria-pressed="status===name" @click="status=String(name)">
              {{title}} {{data.totals[name]}}
            </button>
          </div>
        </div>
        <span class="grow" />
        <SearchInput v-model="keyword" placeholder="查询业务号、核对项" />
      </div>
      <div class="grid-wrap">
        <table class="grid-table">
          <thead><tr>
            <th>核对项</th><th>业务号</th><th>原次</th><th>本次</th><th>变化</th>
          </tr></thead>
          <tbody>
            <tr v-for="row of portion" :key="row.kind+row.key">
              <td class="nowrap">{{row.current?.heading || row.previous?.heading}}</td>
              <td class="mono">{{row.key}}</td>
              <td>
                <button class="btn-link" v-if="row.previous" @click="currentRow=row.previous">
                  {{row.previous.summary || '查看原次'}}
                </button><span v-else>—</span>
              </td>
              <td>
                <button class="btn-link" v-if="row.current" @click="currentRow=row.current">
                  {{row.current.summary || '查看本次'}}
                </button><span v-else>—</span>
              </td>
              <td><StateTag :value="row.status" :terms="motion" /></td>
            </tr>
          </tbody>
        </table>
        <p class="pad center subtle" v-if="!count">两张底稿没有对应变化</p>
      </div>
      <div class="paper-control">
        <button class="stub-number" @click="emit('visit',data.previous)">原次 {{data.previous}}</button>
        <Pager v-if="count>size" v-model="page" v-model:size="size" :total="count" compact />
      </div>
    </div>
  </AsyncState>
  <Once v-if="currentRow" :sheet="currentRow.sheet" :n="currentRow.position" @close="currentRow=undefined" @convert="id=>emit('case',id)" />
</template>
