<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowRight, Building2, Check, ChevronDown, CircleHelp, Info,
  Landmark, LoaderCircle, MapPin, PackageOpen, ShoppingBasket, UserRound, Warehouse,
} from 'lucide-vue-next'
import {
  activate, chooseDepot, chooseShop, depots, depotId, roles, shopId,
  status, stores, today, workstation, type Role,
} from '@/core/station'
import { chineseDay, dayLabel } from '@/core/format'
import { useAction } from '@/core/notices'
import { historic } from './navigator'
import Identity from '@/shared/Identity.vue'
import Modal from '@/shared/Modal.vue'
import Harbour from './Harbour.vue'

const router = useRouter()
const icons = { pos:ShoppingBasket, warehouse:Warehouse, hq:Building2 }
const selected = ref<Role>(workstation.role)
const staff = ref(workstation.operators[selected.value])
const branch = ref(shopId.value)
const location = ref(depotId.value)
const directory = ref(false)
const help = ref(false)
const roleName = computed(() => roles[selected.value].name)
const {working, reason, perform} = useAction()
const count = computed(() => new Set(stores.value.map(x => x.region)).size)
const city = computed(() => stores.value.find(r => r.id === branch.value))
const zone = computed(() => depots.value.find(w => w.id === location.value))
const areas = computed(() => [
  {id:'CN', title:'中国'},
  {id:'JP', title:'日本'},
  {id:'US', title:'美国'}
].map(area => ({
  ...area,
  stores: stores.value.filter(s => s.region === area.id)
})).filter(area => area.stores.length))
const currentShift = computed(() => selected.value === 'pos' && branch.value === shopId.value && status.value?.shift)

watch(selected, role => { staff.value = workstation.operators[role] })

function begin() {
  perform(async () => {
    const role = selected.value
    if (role === 'warehouse') {
      chooseDepot(location.value)
      const linked = stores.value.find(s => s.warehouse_id === location.value)
      if (linked && linked.id !== shopId.value) await chooseShop(linked.id)
    } else {
      await chooseShop(branch.value)
      chooseDepot(city.value!.warehouse_id)
    }
    activate(role, staff.value)
    await router.push(roles[role].start)
  }, true)
}
</script>

<template>
  <main class="entry">
    <section class="scene">
      <header class="scene-top">
        <Identity />
        <div class="estates">
          {{ stores.length }} 家门店 <i /> {{ depots.length }} 座仓库 <i /> {{ count }} 个地区
        </div>
      </header>
      <div class="island">
        <Harbour :selected="selected" @change="selected = $event" />
      </div>
      <footer class="scene-bottom">
        <span>{{ status?.company }}</span>
        <span>经营工作台 {{ status?.version }}</span>
      </footer>
    </section>
    <section class="gateway">
      <header>
        <Identity class="gateway-brand" />
        <button class="help" type="button" @click="help=true">
          <CircleHelp :size="16" />
          岗位指引
        </button>
      </header>
      <form class="onboard" @submit.prevent="begin">
        <div class="welcome">
          <h1>进入工作台</h1>
          <p>{{ chineseDay(today) }}　{{ dayLabel(today) }}</p>
        </div>
        <fieldset class="roles">
          <legend class="sr-only">选择岗位</legend>
          <label
            v-for="(role, key) of roles" :key="key"
            class="role"
            :class="{current: selected === key}"
          >
            <input v-model="selected" type="radio" name="role" :value="key" class="sr-only">
            <component :is="icons[key]" :size="23" class="role-icon" />
            <span class="grow">
              <strong>{{ role.name }}</strong>
              <small>{{ role.hint }}</small>
            </span>
            <span class="tick">
              <Check v-if="selected === key" :size="13" :stroke-width="3" />
            </span>
          </label>
        </fieldset>

        <label class="field">
          <span>{{ selected === 'warehouse' ? '作业仓库' : selected === 'hq' ? '当前经营门店' : '营业门店' }}</span>
          <span class="input-row">
            <MapPin :size="17" />
            <select v-if="selected === 'warehouse'" v-model="location" aria-label="作业仓库">
              <option v-for="wh in depots" :key="wh.id" :value="wh.id">{{ wh.id }}　{{ wh.name }}</option>
            </select>
            <select v-else v-model="branch" aria-label="营业门店">
              <optgroup v-for="group in areas" :key="group.id" :label="group.title">
                <option v-for="s of group.stores" :key="s.id" :value="s.id">{{ s.id }}　{{ s.name }}</option>
              </optgroup>
            </select>
            <ChevronDown :size="17" class="end" />
          </span>
        </label>
        <label class="field">
          <span>当班人</span>
          <span class="input-row">
            <UserRound :size="17" />
            <input v-model="staff" type="text" autocomplete="off" placeholder="姓名或工号" required aria-label="当班人">
          </span>
        </label>
        <p v-if="currentShift" class="notch">
          <Info :size="15" />{{ currentShift.operator }} 的班次仍在营业，进入后可接续处理。
        </p>
        <p v-if="reason" class="form-error" role="alert">{{ reason }}</p>
        <button class="btn-primary launch" type="submit" :disabled="working || !staff.trim()">
          {{ '进入' + roleName }}
          <LoaderCircle v-if="working" :size="19" class="busy" />
          <ArrowRight v-else :size="19" />
        </button>
      </form>
      <footer>
        <span class="station"><i class="dot" />营业服务已连接</span>
        <button type="button" class="btn-link" @click="directory=true">经典应用</button>
      </footer>
    </section>
    <Modal v-if="directory" title="经典应用" subtitle="选择需要接续操作的工作站" @close="directory=false">
      <div class="old-desks">
        <a v-for="item of historic" :key="item.path" :href="item.path">
          <component :is="item.icon" :size="21" />
          <span class="grow">
            <strong>{{ item.name }}</strong>
            <span class="aux">{{ item.detail }}</span>
          </span>
          <ArrowRight :size="16" />
        </a>
      </div>
    </Modal>
    <Modal v-if="help" title="岗位指引" @close="help=false">
      <div class="stack-wide">
        <div class="row-wide align-start">
          <ShoppingBasket class="accent" />
          <div class="stack-tight">
            <h3>收银员</h3>
            <p>选营业门店并登记姓名，进入收银台后清点备用金开班。上一班尚未结束时，请先核对当班人。交接班时按实点现金办理。</p>
            <span class="subtle">当前门店　{{ city?.name }}</span>
          </div>
        </div>
        <hr>
        <div class="row-wide align-start">
          <PackageOpen class="accent" />
          <div class="stack-tight">
            <h3>仓管员</h3>
            <p>选择实际收货仓库，按采购单验收入库。调拨单需由调入方签收，待验和预留库存可在库存明细中查阅。</p>
            <span class="subtle">当前仓库　{{ zone?.name }}</span>
          </div>
        </div>
        <hr>
        <div class="row-wide align-start">
          <Landmark class="accent" />
          <div class="stack-tight">
            <h3>总部经办</h3>
            <p>选择经营门店查账。工作台按营业地日期、当地货币展示销售，集团结算另行核对人民币折算额。</p>
          </div>
        </div>
      </div>
    </Modal>
  </main>
</template>

<style scoped>
.entry {
  display: grid;
  grid-template-columns: minmax(0,1fr) minmax(475px,40%);
  min-height: 100vh;
  min-height: 100dvh;
  background: white;
}
.scene {
  display: flex;
  flex-flow: column nowrap;
  background: #e6f2f1;
  overflow: hidden;
  position: relative;
}
.scene::before {
  content: "";
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(27deg, transparent calc(50% - .45px), #d9eae9 50%, transparent calc(50% + .45px)),
    linear-gradient(-27deg, transparent calc(50% - .45px), #d9eae9 50%, transparent calc(50% + .45px));
  background-size: 116px 59px;
  opacity: .63;
  mask-image: radial-gradient(ellipse closest-side, #000 35%, transparent 110%);
}
.scene-top, .scene-bottom, .gateway > header, .gateway > footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  z-index: 1;
}
.scene-top, .scene-bottom {
  padding-inline: clamp(30px,3.2vw,70px);
}
.scene-top, .gateway > header {
  padding-top: clamp(26px,4.2vh,56px);
}
.scene-bottom, .gateway > footer {
  padding-bottom: clamp(23px,3.7vh,46px);
  color: #54737a;
  font-size: 13px;
}
.estates, .help, .station {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-size: 13px;
  color: #47666f;
}
.estates i {
  background-color: #91b2b7;
  border-radius: 50%;
  width: 3px;
  height: 3px;
  margin-inline: 4px;
}
.station i { color: #20855f }
.island {
  flex: 1;
  display: grid;
  place-items: center;
  z-index: 1;
  padding-top: 4%;
}
.island > div {
  width: min(100%, 113vh, 1160px);
}
.gateway {
  display: flex;
  flex-direction: column;
  gap: 34px;
}
.gateway > header, .gateway > footer {
  padding-inline: clamp(32px,3vw,70px);
}
.gateway-brand { display: none }
.help { margin-left: auto }
.help:hover { color: var(--sea) }
.onboard {
  width: min(76%,430px);
  display: flex;
  flex-flow: column;
  gap: 19px;
  margin: auto;
}
.welcome h1 {
  color: var(--dock);
  font-size: clamp(27px,2.2vw,34px);
  font-weight: 660;
}
.welcome p {
  color: var(--quiet);
  font-size: 14px;
  margin-top: 8px;
}
.roles { display: grid; gap: 9px; margin-block: 5px }
.role {
  border: 1px solid var(--line);
  border-radius: 9px;
  display: flex;
  align-items: center;
  padding: 14px 18px;
  gap: 15px;
  transition: border-color .15s, background-color .15s;
  position: relative;
}
.role:has(:focus-visible) { outline: 3px solid var(--focus); outline-offset: 3px }
.role:hover { border-color: #94b4b8 }
.role.current {
  background-color: var(--mist);
  border-color: var(--sea);
  box-shadow: inset 0 0 0 .6px var(--sea);
}
.role-icon { color: #647980 }
.role.current .role-icon { color: var(--sea) }
.role strong { display: block; font-size: 16px; font-weight: 610 }
.role small {
  display: block;
  margin-top: 2px;
  color: var(--quiet);
  font-size: 13px;
}
.tick {
  display: flex;
  flex: none;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--field);
  border-radius: 50%;
  width: 19px;
  height: 19px;
}
.current .tick { border-color: var(--sea); background: var(--sea); color: #fff }
.current strong { color: var(--port-over) }
.input-row { position: relative; display: flex; align-items: center }
.input-row > svg {
  position: absolute;
  left: 14px;
  color: var(--quiet);
  pointer-events: none;
}
.input-row > svg.end { left: auto; right: 13px }
.input-row :is(input[type=text],select) {
  width: 100%;
  height: 45px;
  padding-left: 41px;
  padding-right: 37px;
  appearance: none;
  text-overflow: ellipsis;
}
.launch {
  width: 100%;
  height: 48px;
  margin-top: 6px;
  gap: 13px;
  font-size: 16px;
  font-weight: 570;
}
.old-desks a {
  display: flex;
  align-items: center;
  gap: 15px;
  padding: 13px 10px;
  border-bottom: 1px solid var(--rule);
}
.old-desks a:hover { background-color: var(--mist) }
.old-desks a:last-child { border-bottom: 0 }
@media(max-height:815px) {
  .onboard { gap: 14px }
  .role { padding-block: 10px }
  .gateway { gap: 19px }
  .roles { margin-block: 0; gap: 7px }
  .scene-top, .gateway > header { padding-top: 19px }
  .scene-bottom, .gateway > footer { padding-bottom: 18px }
}
@media(max-width:1030px) {
  .estates { display: none }
  .entry { grid-template-columns: minmax(0,1fr) 435px }
  .onboard { width: 82% }
}
@media(max-width:800px) {
  .scene { display: none }
  .entry { display: block }
  .gateway { min-height: 100dvh; gap: 28px }
  .gateway > header, .gateway > footer { padding-inline: 24px }
  .gateway-brand { display: inline-flex }
  .onboard { width: min(100% - 44px,450px) }
}
@media(max-width:500px) {
  .roles { gap: 8px }
  .role { padding: 10px 14px }
  .role small { font-size: 12px }
  .onboard { gap: 16px }
  .gateway { gap: 25px }
}
</style>
