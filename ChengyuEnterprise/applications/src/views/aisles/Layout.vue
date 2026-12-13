<script setup lang="ts">
import { computed,ref,shallowRef,watch } from 'vue'
import { MapPinned, RefreshCw, Tags } from 'lucide-vue-next'
import { current,issue } from '@/core/district'
import { useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import { shop,storeShort,today,workstation } from '@/core/station'
import { numeric,percent } from '@/core/format'
import { useAction } from '@/core/notices'
import { racks, type Floor,type Route,type Path } from '@/core/aisles'
import type { Control } from '@/core/rail'
import { separate } from '@/core/register'
import type { Product } from '@/core/catalog'
import ProductLookup from '@/shared/ProductLookup.vue'
import AsyncState from '@/shared/AsyncState.vue'
import FloorMap from './FloorMap.vue'
import Cabinet from './Cabinet.vue'
import Locate from './Locate.vue'
import Setup from './Setup.vue'
import Checks from './Checks.vue'
import Moves from './Moves.vue'

const jump=useJump()
const tab=ref(jump.read('view','plan'))
const date=ref(today.value)
const menus={plan:'卖场图',walk:'巡架动线',checks:'巡架与补面',moves:'调架单',paths:'货架与通道'}
const code=ref(jump.read('fixture','A4'))
const opening=ref(jump.read('fixture'))
const article=ref(jump.read('sku'))
const config=ref('')
const link=shallowRef<Path>()
const history=ref('')
const product=ref<Product>()
const start=ref('IN')
const end=ref('OUT')
const goods=ref('')
const selected=ref<string[]>([])
const route=shallowRef<Route>()
const {perform,working,reason}=useAction()
const {data,loading,error,refresh}=useRead<Floor>('floor',current(()=>({date:date.value})))
const panels=useRead<Control>('rail/control',current())
const fixtures=computed(()=>racks(data.value))
const active=computed(()=>fixtures.value.find(r=>r.code===code.value))
const linked=computed(()=>panels.data.value?.rows.filter(r=>r.fixture===code.value)||[])
const hq=computed(()=>workstation.role==='hq')
const railPath=computed(()=>'/'+workstation.role+'/rail')
watch([start,end,goods,selected,date],()=>{route.value=undefined},{deep:true})
function choose(key:string){
  code.value=key
  if(tab.value==='walk'){
    const i=selected.value.indexOf(key)
    if(i===-1)selected.value.push(key)
    else selected.value.splice(i,1)
  }
}
function inspect(fixture:string){
  article.value=''
  code.value=fixture
  opening.value=fixture
}
function check(batch:string){
  opening.value=''
  history.value=batch
  tab.value='checks'
}
function edit(key:string,way?:Path){
  config.value=key
  link.value=way
}
function walk(){
  perform(async()=>{
    route.value=await issue<Route>('floor/walk',{start:start.value,end:end.value,date:date.value,
      articles:separate(goods.value),fixtures:selected.value})
  },true)
}
function save(){
  config.value=''
  refresh()
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>{{hq?'陈列与巡架':'卖场巡架'}}</h1><p>{{storeShort(shop)}}　/　楼面主管 · 货架、动线与商品位置</p></div>
      <div class="actions">
        <button class="btn" @click="refresh"><RefreshCw :size="16"/>更新卖场图</button>
        <button v-if="hq" class="btn" @click="jump.move('/hq/baskets')">联购分析</button>
        <button class="btn-primary" @click="jump.move(railPath)"><Tags :size="16"/>货架价签</button>
      </div>
    </header>
    <nav class="tabs">
      <button v-for="(name,k) in menus" :key="k" :aria-pressed="tab===k" @click="tab=k">{{name}}</button>
    </nav>
    <AsyncState :loading="loading&&!data" :error @retry="refresh">
      <template v-if="data">
        <template v-if="tab==='plan'||tab==='walk'">
          <div class="surface">
            <div class="tools">
              <label class="field-inline">陈列日<input type="date" v-model="date"></label>
              <div class="lookup">
                <ProductLookup v-model="product" repeated all placeholder="按商品查询货位" @select="article=$event.sku"/>
              </div>
              <span class="grow"/>
              <span class="subtle">{{fixtures.length}} 处 · {{numeric(data.summary.variety)}} 品 · {{numeric(data.summary.facing)}} 排面</span>
            </div>
          </div>
          <div class="desk-columns">
            <div class="surface pad">
              <FloorMap :map="data" :selected="code" :route="tab==='walk'?route:undefined" @select="choose"/>
            </div>
            <section v-if="tab==='walk'" class="surface pad stack">
              <h2>巡架任务</h2>
              <div class="form-grid">
                <label class="field"><span>起点</span><select v-model="start">
                  <option v-for="r in fixtures" :key="r.code" :value="r.code">{{r.code}} · {{r.name}}</option>
                </select></label>
                <label class="field"><span>终点</span><select v-model="end">
                  <option v-for="r in fixtures" :key="r.code" :value="r.code">{{r.code}} · {{r.name}}</option>
                </select></label>
              </div>
              <p>需巡货架　<b>{{selected.join('、')||'点选卖场图'}}</b></p>
              <label class="field"><span>沿路查找商品</span><textarea rows="2" v-model="goods" placeholder="货号或柜台码，用逗号分隔"/></label>
              <button class="btn-primary" @click="walk" :disabled="working"><MapPinned :size="16"/>安排动线</button>
              <p class="attention-line warn" role="alert" v-if="reason">{{reason}}</p>
              <template v-if="route">
                <strong>{{route.steps}} 步 · {{route.stops.length}} 站</strong>
                <p class="subtle">{{route.path.join(' → ')}}</p>
                <div v-for="(s,n) in route.stops" :key="s.code" class="stack">
                  <button class="btn" @click="inspect(s.code)">{{n+1}}　{{s.code}} · {{s.title}}</button>
                  <small class="subtle">走 {{s.from_last}} 步　{{s.pick.join('、')}}</small>
                </div>
                <p v-if="route.missing.length" class="attention-line warn">未经过 {{route.missing.join('、')}}</p>
                <p v-if="route.arrived===false" class="attention-line warn">无法抵达所选终点</p>
              </template>
            </section>
            <section v-else-if="active" class="surface">
              <header class="desk-title"><h2>{{active.code}} · {{active.name}}</h2></header>
              <div class="pad stack">
                <p class="subtle">{{active.floor}}　{{active.area}} · {{active.location}}</p>
                <dl class="stub-list">
                  <dt>责任人</dt><dd>{{active.lead}}</dd><dt>层数</dt><dd>{{active.tiers}} 层</dd>
                  <dt>宽度</dt><dd>{{numeric(active.width)}} mm</dd>
                  <dt>已占排面</dt><dd>{{active.facing}} / {{active.capacity}}</dd>
                  <dt>排面利用率</dt><dd>{{percent(active.used_bp)}}</dd>
                  <dt>陈列基本单位</dt><dd>{{numeric(active.units)}}</dd>
                </dl>
                <button class="btn-primary" @click="inspect(active.code)">查看陈列</button>
                <button v-for="r in linked" :key="r.code" class="btn" @click="jump.move(railPath,{panel:r.code})">
                  <Tags :size="15"/>{{r.name}} · {{r.sockets}} 签
                </button>
                <button class="btn" @click="tab='walk';selected=[active.code]">安排巡架</button>
                <p class="subtle">相邻通道</p>
                <div v-for="p in data.paths.filter(p=>p.source===code||p.target===code)" :key="p.source+p.target" class="actions">
                  <button class="btn-link" @click="code=p.source===code?p.target:p.source">{{p.source}} {{p.one_way?'→':'↔'}} {{p.target}}</button>
                  <span class="grow"/>{{p.steps}} 步
                </div>
              </div>
            </section>
          </div>
        </template>
        <template v-if="tab==='paths'">
          <div class="surface">
            <header class="desk-title">
              <h2>货架资料</h2>
              <div class="actions"><button class="btn" @click="edit('way')">登记通道</button>
                <button class="btn-primary" @click="edit('new')">增设货架</button>
              </div>
            </header>
            <div class="grid-wrap">
              <table class="grid-table">
                <thead><tr><th>货位</th><th>区域</th><th>责任人</th><th class="num">容量</th><th class="num">剩余</th><th>通道与步数</th><th>管理</th></tr></thead>
                <tbody><tr v-for="r in fixtures" :key="r.code">
                  <td><button class="btn-link" @click="inspect(r.code)">{{r.code}} · {{r.name}}</button></td>
                  <td>{{r.floor}} {{r.area}}</td><td>{{r.lead}}</td><td class="num">{{r.capacity}}</td><td class="num">{{r.remaining}}</td>
                  <td><div class="actions">
                    <button class="btn-link" v-for="p in data.paths.filter(a=>a.source===r.code)" :key="p.target"
                      @click="edit('way',p)">{{p.one_way?'→':'↔'}} {{p.target}} · {{p.steps}}</button>
                  </div></td>
                  <td><button class="btn btn-small" @click="edit(r.code)">编辑</button></td>
                </tr></tbody>
              </table>
            </div>
          </div>
        </template>
        <Checks v-if="tab==='checks'" :fixtures :batch="history" @open="inspect" @reset="history=''"/>
        <Moves v-if="tab==='moves'" :fixtures @changed="refresh"/>
        <Setup v-if="config" :fixtures :mode="config" :link @close="config=''" @saved="save"/>
        <Locate v-if="article" :sku="article" :date @close="article=''" @inspect="inspect"/>
        <Cabinet v-if="opening" :code="opening" :date :fixtures @close="opening=''" @changed="refresh" @checked="check"
          @history="opening='';article=$event"/>
      </template>
    </AsyncState>
  </section>
</template>

<style scoped>
.lookup { width:min(100%,24rem) }
</style>
