<script setup lang="ts">
import { onMounted, onBeforeUnmount, computed } from 'vue'
import { useRoute } from 'vue-router'
import { LoaderCircle, RefreshCw } from 'lucide-vue-next'
import { bootstrap, refreshStatus, status, startupError, depotId, shopId } from './core/station'
import Workbench from './shell/Workbench.vue'
import Identity from './shared/Identity.vue'
import Notices from './shared/Notices.vue'

const route = useRoute()
const active = computed(() => route.path + ':' + shopId.value + ':' + depotId.value)
function resume() {
  if (document.visibilityState === 'visible' && status.value) refreshStatus().catch(() => {})
}
onMounted(() => {
  bootstrap()
  document.addEventListener('visibilitychange', resume)
})
onBeforeUnmount(() => document.removeEventListener('visibilitychange', resume))
</script>

<template>
  <div v-if="!status" class="loading-screen">
    <Identity />
    <div v-if="startupError" class="stack">
      <p>{{ startupError }}</p>
      <button class="btn" @click="bootstrap"><RefreshCw :size="16" />重新连接</button>
    </div>
    <div v-else class="row subtle"><LoaderCircle class="busy" :size="17" />正在连接营业服务</div>
  </div>
  <RouterView v-else-if="route.path === '/'" />
  <Workbench v-else>
    <RouterView v-slot="{Component}">
      <component :is="Component" :key="active" />
    </RouterView>
  </Workbench>
  <Notices />
</template>

<style scoped>
.loading-screen {
  display: flex;
  flex-direction: column;
  gap: 24px;
  min-height: 100dvh;
  justify-content: center;
  align-items: center;
}
</style>
