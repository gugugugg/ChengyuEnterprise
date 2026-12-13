<script setup lang="ts">
import { depotId, depots, chooseDepot, workstation } from '@/core/station'
</script>

<template>
  <select
    v-if="workstation.role !== 'warehouse'"
    :value="depotId"
    aria-label="选择仓库"
    @change="chooseDepot(($event.target as HTMLSelectElement).value)"
  >
    <option v-for="row in depots" :key="row.id" :value="row.id">{{ row.name }} · {{ row.id }}</option>
  </select>
</template>
