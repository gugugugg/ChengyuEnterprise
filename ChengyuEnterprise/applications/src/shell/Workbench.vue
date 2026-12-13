<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ArrowLeft, ArrowUpRight, Check, ChevronDown, ChevronRight,
  CircleUserRound, CircleX, CloudOff, Command, MapPin, Menu,
  PanelLeftClose, PanelLeftOpen, Search, Shuffle, Warehouse, X,
} from 'lucide-vue-next'
import { menu, workstations, historic } from './navigator'
import {
  activate, chooseDepot, chooseShop, depot, depots, operator,
  roles, shop, status, storeShort, stores, today, workstation, type Role,
} from '@/core/station'
import { dayLabel, regions } from '@/core/format'
import { useAction } from '@/core/notices'
import Identity from '@/shared/Identity.vue'
import Modal from '@/shared/Modal.vue'
import SearchInput from '@/shared/SearchInput.vue'

const route = useRoute()
const router = useRouter()
const role = computed(() => workstation.role)
const home = computed(() => roles[role.value])
const groups = computed(() => menu[role.value])
const screen = computed(() => workstations.find(s => s.path === route.path))
const inWarehouse = computed(() => role.value === 'warehouse')
const currentName = computed(() => inWarehouse.value ? depot.value.name : storeShort(shop.value))
const kiosk = computed(() => role.value === 'pos')
const remembered = localStorage.getItem('cy.rail') === 'short'
const narrow = ref(remembered)
const drawer = ref(false)
const dialog = ref<'site'|'search'|'user' | null>(null)
const query = ref('')
const employee = ref('')
const {reason, perform, working} = useAction()
const activeRail = ref<HTMLElement>()

const candidates = computed(() => {
  const keyword = query.value.trim().toLowerCase()
  return groups.value
    .map(g => ({
      ...g,
      links: g.links.filter(item => [item.name,item.section,item.words,item.path].join(' ').toLowerCase().includes(keyword)),
    }))
    .filter(g => g.links.length)
})

const sites = computed(() => {
  const raw = inWarehouse.value ? depots.value : stores.value
  const keyword = query.value.trim().toLowerCase()
  return raw.filter(item => [item.name,item.id,item.region].join(' ').toLowerCase().includes(keyword))
})

function openMode(mode: 'site' | 'search' | 'user') {
  query.value = ''
  employee.value = operator.value
  reason.value = ''
  dialog.value = mode
  drawer.value = false
}

function changeSite(key: string) {
  perform(async () => {
    if (inWarehouse.value) {
      const linked = stores.value.find(s => s.warehouse_id === key)
      if (linked && shop.value.id !== linked.id) await chooseShop(linked.id)
      chooseDepot(key)
    } else {
      await chooseShop(key)
      chooseDepot(shop.value.warehouse_id)
    }
    dialog.value = null
  }, true)
}

function switchStaff() {
  activate(role.value, employee.value.trim())
  dialog.value = null
}

function searchFirst() {
  const first = candidates.value[0]?.links[0]
  if (first) {
    router.push(first.path)
    dialog.value = null
  }
}

function flip() {
  narrow.value = !narrow.value
  localStorage.setItem('cy.rail', narrow.value ? 'short' : 'long')
}

function go(role: Role) {
  dialog.value = null
  router.push(roles[role].start)
}

function keys(event: KeyboardEvent) {
  if (!dialog.value && event.key === 'Escape') drawer.value = false
  if (event.key.toLowerCase() === 'k' && (event.ctrlKey || event.metaKey)) {
    event.preventDefault()
    if (!document.querySelector('dialog[open]')) openMode('search')
  }
}

watch(() => route.path, () => {
  drawer.value = false
  dialog.value = null
})
onMounted(() => {
  window.addEventListener('keydown', keys)
  const selected = activeRail.value?.querySelector('[aria-current=page]')
  selected?.scrollIntoView({block:'nearest'})
})
onBeforeUnmount(() => window.removeEventListener('keydown', keys))
</script>

<template>
  <div class="workbench" :class="{short:narrow || kiosk, kiosk, 'drawer-open':drawer}">
    <button v-if="drawer" class="scrim" aria-label="关闭导航" @click="drawer=false" />
    <aside>
      <RouterLink class="mark" to="/" aria-label="返回岗位选择">
        <Identity inverse tiny />
      </RouterLink>
      <button type="button" class="menu-close" aria-label="关闭导航" @click="drawer=false">
        <X :size="19" />
      </button>
      <nav ref="activeRail" aria-label="岗位工作区">
        <section v-for="g in groups" :key="g.title">
          <h2>{{ g.title }}</h2>
          <RouterLink v-for="item in g.links" :key="item.path" :to="item.path" :title="item.name" :aria-label="item.name">
            <component :is="item.icon" :size="kiosk ? 20 : 18" />
            <span>{{ item.name }}</span>
          </RouterLink>
        </section>
      </nav>
      <div class="leave">
        <RouterLink to="/" class="swap" title="切换岗位">
          <Shuffle :size="17" />
          <span>切换岗位</span>
        </RouterLink>
        <button v-if="!kiosk" class="rail-switch" @click="flip" :title="narrow ? '展开菜单' : '收起菜单'">
          <PanelLeftOpen v-if="narrow" :size="18" />
          <PanelLeftClose v-else :size="18" />
        </button>
      </div>
    </aside>

    <div class="workspace">
      <header class="deskbar">
        <button type="button" class="btn-icon mobile-nav" aria-label="打开导航" @click="drawer = true">
          <Menu :size="21" />
        </button>
        <div class="crumbs">
          <RouterLink :to="home.start">{{ home.title }}</RouterLink>
          <ChevronRight :size="14" />
          <span>{{ screen?.name }}</span>
        </div>
        <button class="location" type="button" title="切换作业地点" @click="openMode('site')">
          <Warehouse v-if="inWarehouse" :size="17" />
          <MapPin v-else :size="17" />
          <span class="truncate">{{ currentName }}</span>
          <ChevronDown :size="14" />
        </button>
        <button
          v-if="!status?.online"
          class="tag orange offline"
          @click="router.push(kiosk ? '/pos/sync' : '/hq/sync')"
        ><CloudOff :size="14" />离线</button>
        <div class="day">
          <span>{{ today.replaceAll('-',' / ') }}</span>
          <span>{{ dayLabel(today) }}</span>
        </div>
        <button class="btn-icon" type="button" aria-label="查找功能" title="查找功能 (Ctrl K)" @click="openMode('search')">
          <Search :size="19" />
        </button>
        <span class="rule" />
        <button type="button" class="user" title="当前经办人" @click="openMode('user')">
          <span class="avatar">{{ operator[0] }}</span>
          <span class="clerk truncate">{{ operator }}</span>
          <ChevronDown :size="14" />
        </button>
      </header>
      <div class="workspace-view">
        <slot />
      </div>
    </div>
  </div>

  <Modal
    v-if="dialog === 'site'"
    :title="inWarehouse ? '切换作业仓库' : '切换经营门店'"
    :error="reason"
    :pending="working"
    @close="dialog=null"
  >
    <div class="stack">
      <SearchInput v-model="query" placeholder="名称或编号" autofocus />
      <div class="location-list">
        <button
          v-for="item in sites"
          :key="item.id"
          type="button"
          :disabled="working"
          :class="{current:item.id === (inWarehouse ? depot.id : shop.id)}"
          @click="changeSite(item.id)"
        >
          <span class="grow">
            <strong>{{ item.name }}</strong>
            <span class="aux">{{ item.id }}　{{ regions[item.region] || item.region }}　{{ item.currency }}</span>
          </span>
          <Check v-if="item.id === (inWarehouse ? depot.id : shop.id)" :size="17" />
        </button>
      </div>
      <p v-if="!sites.length" class="subtle">没有匹配的经营地点。</p>
    </div>
  </Modal>

  <Modal
    v-if="dialog === 'user'"
    title="岗位与经办人"
    submit="更新姓名"
    size="sm"
    :disabled="!employee.trim()"
    @close="dialog=null"
    @submit="switchStaff"
  >
    <div class="stack-wide">
      <label class="field">
        <span>经办人姓名或工号</span>
        <input v-model="employee" type="text" autocomplete="off" required>
      </label>
      <p class="gloss" v-if="kiosk && status?.shift">
        当前班次由 {{ status.shift.operator }} 开启。更新经办人后，原班次仍归开班人。
      </p>
      <hr>
      <div class="location-list">
        <button
          v-for="(item,key) in roles" :key="key"
          type="button"
          :class="{current:key===role}"
          @click="go(key)"
        >
          <CircleUserRound :size="18" />
          <strong class="grow">{{ item.name }}</strong>
          <span class="aux">{{ workstation.operators[key] }}</span>
          <ChevronRight :size="15" />
        </button>
      </div>
      <RouterLink class="btn-link" to="/">
        <ArrowLeft :size="15" />返回岗位选择
      </RouterLink>
    </div>
  </Modal>

  <Modal v-if="dialog==='search'" title="查找功能" @close="dialog=null">
    <div class="stack-wide">
      <SearchInput v-model="query" placeholder="输入业务关键词" autofocus @submit="searchFirst" />
      <div v-for="group in candidates" :key="group.title" class="find-section">
        <h3>{{ group.title }}</h3>
        <div class="location-list">
          <RouterLink v-for="item in group.links" :key="item.path" :to="item.path" @click="dialog=null">
            <component :is="item.icon" :size="17" />
            <span class="grow">{{ item.name }}</span>
            <ChevronRight :size="14" />
          </RouterLink>
        </div>
      </div>
      <div v-if="!query.trim()" class="find-section">
        <h3>经典应用</h3>
        <div class="location-list">
          <a v-for="item in historic" :key="item.path" :href="item.path">
            <component :is="item.icon" :size="17" />
            <span class="grow">{{ item.name }}</span>
            <ArrowUpRight :size="14" />
          </a>
        </div>
      </div>
      <div v-if="!candidates.length" class="empty-state">
        <CircleX :size="20" />
        <p>当前岗位没有匹配的功能</p>
        <RouterLink to="/">切换岗位</RouterLink>
      </div>
    </div>
  </Modal>
</template>

<style scoped>
.workbench {
  --rail: 204px;
  display: grid;
  grid-template-columns: var(--rail) minmax(0,1fr);
  min-height: 100dvh;
  align-items: start;
}
.workbench.short { --rail: 74px }
.workbench.kiosk { --rail: 92px }
.workspace { min-width: 0 }
.workspace-view { min-width: 0 }
aside {
  height: 100dvh;
  position: sticky;
  top: 0;
  display: flex;
  flex-flow: column;
  background: var(--dock);
  color: #d8e5e8;
}
.mark {
  display: flex;
  align-items: center;
  gap: 7px;
  height: var(--bar-height);
  flex-shrink: 0;
  border-bottom: 1px solid rgb(255 255 255 / 9%);
  padding: 0 22px;
}
aside :focus-visible { outline-color: var(--glass) }
nav {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 20px;
  padding: 20px 11px 25px;
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-color: #3e6375 transparent;
}
nav h2 {
  margin: 0 11px 6px;
  color: #97b2bf;
  font-size: 12px;
  font-weight: 500;
}
nav a {
  display: flex;
  align-items: center;
  gap: 11px;
  color: #d4e4eb;
  padding: 9px 12px;
  min-height: 41px;
  border-radius: 6px;
  margin-top: 2px;
}
nav a:hover, .swap:hover, .rail-switch:hover { color: white; background: #234758 }
nav a.router-link-exact-active {
  font-weight: var(--medium);
  color: #e9fffa;
  background: #286062;
}
nav a.router-link-exact-active svg { color: #a2f0d7 }
.leave {
  display: flex;
  gap: 4px;
  align-items: center;
  padding: 12px;
  border-top: 1px solid rgb(255 255 255 / 10%);
}
.swap, .rail-switch {
  color: #c1d6dd;
  display: inline-flex;
  gap: 10px;
  align-items: center;
  padding: 9px 11px;
  border-radius: 6px;
  font-size: 13px;
}
.swap { flex: 1 }
.rail-switch { padding: 9px }
.scrim, .mobile-nav, .menu-close { display: none }
.deskbar {
  position: sticky;
  top: 0;
  z-index: 20;
  display: flex;
  gap: 15px;
  background: white;
  height: var(--bar-height);
  padding: 0 var(--space);
  align-items: center;
  border-bottom: 1px solid var(--line);
}
.crumbs, .location, .user, .day {
  display: flex;
  align-items: center;
  gap: 8px;
  white-space: nowrap;
  color: var(--text);
  font-size: 13px;
}
.crumbs a { color: var(--quiet) }
.crumbs a:hover { color: var(--sea) }
.crumbs span { color: var(--ink); font-weight: var(--medium) }
.crumbs svg { color: #90a4ac }
.location {
  min-height: 35px;
  min-width: 0;
  margin-left: auto;
  padding-inline: 9px;
  font-size: 14px;
  font-weight: var(--medium);
}
.location:hover, .user:hover { background: var(--hover) }
.offline { height: 25px }
.day { color: var(--quiet); font-size: 13px; gap: 9px }
.avatar {
  display: inline-flex;
  justify-content: center;
  align-items: center;
  width: 31px;
  height: 31px;
  color: var(--port);
  background: var(--foam);
  border-radius: 50%;
  font-size: 14px;
  font-weight: var(--strong);
}
.user {
  padding: 4px 7px;
  margin-right: -7px;
  font-size: 14px;
}
.clerk { max-width: 9em }
.location-list { display: grid; gap: 3px }
.location-list button, .location-list a {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 13px;
  color: var(--text);
  border-radius: 6px;
  text-align: left;
}
.location-list button:hover, .location-list a:hover { background: var(--hover) }
.location-list .current {
  background: var(--foam);
  color: var(--port);
}
.find-section h3 {
  color: var(--quiet);
  font-size: 12px;
  padding: 0 13px 6px;
}
@media(min-width: 1001px) {
  .short nav {
    padding-inline: 10px;
    gap: 14px;
  }
  .short .mark { justify-content: center; padding: 0 }
  .short nav a, .short .swap { justify-content: center }
  .short nav h2, .short .mark :deep(span span),
  .short:not(.kiosk) nav a span, .short:not(.kiosk) .swap span { display: none }
  .short .leave { flex-direction: column; padding-inline: 7px }
  .short nav section + section { padding-top: 9px; border-top: 1px solid rgb(255 255 255 / 9%) }
  .kiosk nav a, .kiosk .swap {
    flex-direction: column;
    padding: 9px 0;
    gap: 4px;
    font-size: 12px;
  }
}
@media(max-width:1120px) {
  .deskbar { gap: 9px }
  .day { display: none }
}
@media(max-width:1000px) {
  .workbench { display: block }
  .mobile-nav { display: inline-flex; margin-left: -6px }
  .mobile-nav, .menu-close { color: var(--port) }
  .menu-close {
    display: inline-flex;
    color: white;
    position: absolute;
    right: 13px;
    top: 18px;
  }
  aside {
    position: fixed;
    left: 0;
    width: min(265px,88vw);
    z-index: 45;
    display: none;
  }
  .rail-switch { display: none }
  .drawer-open aside { display: flex }
  .scrim {
    display: block;
    position: fixed;
    z-index: 42;
    inset: 0;
    background-color: rgb(12 36 48 / 35%);
  }
  nav a { min-height: 43px }
}
@media(max-width:680px) {
  .crumbs a, .crumbs svg, .clerk, .user svg, .deskbar .rule { display: none }
  .deskbar { gap: 5px }
  .location { font-size: 13px; gap: 5px; padding-inline: 4px }
  .crumbs { font-size: 14px }
  .user { padding-inline: 5px }
}
@media(max-width:430px) {
  .location .lucide-map-pin, .location .lucide-warehouse { display:none }
}
</style>
