<script lang="ts" setup>
defineProps<{inverse?: boolean; tiny?: boolean}>()
</script>
<template>
  <span class="identity" :class="{inverse,tiny}">
    <svg viewBox="0 0 44 44" width="39" height="39" aria-hidden="true">
      <path d="M1 29h11L23 3h11L21 35H5Z" fill="currentColor" />
      <path d="M26 35 33 18 42 35Z" class="island" />
      <path d="M8 40h30" stroke-width="3" stroke-linecap="round" class="wave" />
    </svg>
    <span>澄屿商业</span>
  </span>
</template>
<style scoped>
.identity {
  display: inline-flex;
  align-items: center;
  gap: 11px;
  font-size: 21px;
  font-weight: 700;
  letter-spacing: .015em;
  color: var(--port);
  white-space: nowrap;
}
.island { fill: #279c8f }
.wave { stroke: #279c8f }
.inverse { color: white }
.inverse .island { fill: var(--glass) }
.inverse .wave { stroke: var(--glass) }
.tiny { font-size: 19px; gap: 9px }
.tiny svg { width: 31px; height: 31px }
</style>
