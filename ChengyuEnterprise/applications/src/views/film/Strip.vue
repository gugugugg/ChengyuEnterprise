<script setup lang="ts">
import { ref } from 'vue'
import { Minus, Plus } from 'lucide-vue-next'

defineProps<{lines:string[];caption?:string;subtitle?:string;dense?:boolean}>()
const zoom=ref(100)
</script>

<template>
  <figure class="strip" :class="{dense}">
    <figcaption v-if="caption||subtitle">
      <div><strong>{{caption}}</strong><small v-if="subtitle" class="aux">{{subtitle}}</small></div>
      <div class="row-tight" v-if="!dense">
        <button type="button" class="btn-icon" aria-label="缩小" @click="zoom-=10" :disabled="zoom<=60"><Minus :size="14"/></button>
        <span>{{zoom}}%</span>
        <button type="button" class="btn-icon" aria-label="放大" @click="zoom+=10" :disabled="zoom>=200"><Plus :size="14"/></button>
      </div>
    </figcaption>
    <div class="table-light">
      <div class="paper" :style="{fontSize:zoom+'%'}">
        <pre>{{lines.join('\n')}}</pre>
      </div>
    </div>
  </figure>
</template>

<style scoped>
.strip { display:flex; flex-direction:column; border-radius:7px; overflow:hidden; border:1px solid var(--line); min-width:0 }
figcaption { display:flex; align-items:center; justify-content:space-between; gap:12px; padding:10px 15px; background:var(--light); font-size:13px }
figcaption strong { overflow-wrap:anywhere }
.table-light { background:#dfe7e6; padding:22px; overflow:auto; max-height:60vh; flex:1; font-size:13px }
.paper { background:#fffef9; color:#263130; width:fit-content; margin:auto; padding:22px 18px; box-shadow:0 1px 4px #16383924; border-block:1px dashed #acc2b9 }
pre { margin:0; font:inherit; line-height:1.6; font-family:Consolas,"Noto Sans Mono CJK SC","NSimSun",monospace; font-variant-ligatures:none; white-space:pre }
.dense .table-light { font-size:12px; padding:14px }
.dense .paper { padding:14px }
</style>
