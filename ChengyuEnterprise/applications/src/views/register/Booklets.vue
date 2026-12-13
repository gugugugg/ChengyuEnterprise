<script setup lang="ts">
import { ref } from 'vue'
import { ArrowRight, BookCopy, Plus, RefreshCw } from 'lucide-vue-next'
import { subjects, transfer, type Book } from '@/core/register'
import { current } from '@/core/district'
import { numeric, stamp } from '@/core/format'
import { useJump } from '@/core/params'
import { useList } from '@/core/lists'
import { today, shop, storeShort } from '@/core/station'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import SearchInput from '@/shared/SearchInput.vue'
import Collect from './Collect.vue'
import BookDrawer from './BookDrawer.vue'
import Crosswalk from './Crosswalk.vue'

const jump=useJump()
const id=ref(jump.read('id'))
const family=ref(jump.read('family'))
const status=ref('')
const label=ref('')
const source=ref('')
const create=ref(false)
const formats=ref(false)
const books=useList<Book>('register/booklets',current(()=>({
  family:family.value,status:status.value,label:label.value,source:source.value,
})))
function reset() {
  status.value=label.value=source.value=books.search.value=''
  family.value=''
  jump.consume('family')
}
function show(data:Book) {
  create.value=false
  reset()
  family.value=data.family
  books.page.value=1
  books.refresh()
  id.value=data.id
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>联合登记</h1><p>{{storeShort(shop)}}　/　{{today}}　·　资料交接簿</p></div>
      <div class="actions">
        <button class="btn" @click="books.refresh"><RefreshCw :size="16"/>刷新</button>
        <button class="btn" @click="formats=true"><BookCopy :size="16"/>旧表字典</button>
        <button class="btn-primary" @click="create=true"><Plus :size="16"/>新建交接簿</button>
      </div>
    </header>
    <div class="surface">
      <nav class="tabs">
        <button :aria-pressed="!family" @click="family=''">全部资料</button>
        <button v-for="(title,key) in subjects" :key="key" :aria-pressed="family===key" @click="family=key">{{title}}</button>
      </nav>
      <div class="tools">
        <SearchInput v-model="books.search.value" placeholder="交接簿号或题名" @submit="books.find"/>
        <select aria-label="办理状态" v-model="status"><option value="">全部状态</option>
          <option v-for="([name],key) in transfer" :key="key" :value="key">{{name}}</option>
        </select>
        <input v-model.trim="source" aria-label="来源代号" placeholder="来源代号">
        <input v-model.trim="label" aria-label="场次或批号" placeholder="场次或批号">
        <button class="btn-link" @click="reset">重置</button>
      </div>
      <RecordSet :source="books" label="还没有符合条件的交接簿" hint="新建交接簿，可从本店抽取资料或接收分店文件。">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>题名与簿号</th><th>资料 / 来源</th><th>资料日期</th><th>场次</th>
              <th class="num">行数</th><th>交接人</th><th>办理进度</th><th></th></tr></thead>
            <tbody>
              <tr v-for="b in items" :key="b.id">
                <td><button class="btn-link" @click="id=b.id">{{b.title}}</button><p class="subtle mono">{{b.id}}</p></td>
                <td>{{subjects[b.family]}}<p class="subtle">{{b.source==='chain'?'连锁主档':b.source}}</p></td>
                <td>{{b.as_of}}</td><td>{{b.label||'—'}}</td><td class="num">{{numeric(b.expected)}}</td>
                <td>{{b.collector}}<p class="subtle">{{stamp(b.collected_at)}}</p></td>
                <td><StateTag :value="b.status" :terms="transfer"/></td>
                <td><button class="btn-link" @click="id=b.id">查办</button></td>
              </tr>
            </tbody>
          </table>
        </template>
      </RecordSet>
    </div>
    <div class="row-between wrap">
      <span class="gloss">核发后可从中心主档查阅正式编号及修订次序。</span>
      <button class="btn-link" @click="jump.move('/hq/master',{family})">主档与对照号<ArrowRight :size="15"/></button>
    </div>
    <Collect v-if="create" :initial="family" @done="show" @close="create=false"/>
    <Crosswalk v-if="formats" :initial="family" @close="formats=false"/>
    <BookDrawer v-if="id" :id="id" @changed="books.refresh" @close="id='';jump.consume('id')"/>
  </section>
</template>
