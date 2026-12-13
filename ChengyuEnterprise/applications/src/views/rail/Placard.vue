<script setup lang="ts">
import { measures, type Screen } from '@/core/rail'
import { money } from '@/core/format'
defineProps<{screen?:Screen;mask?:string}>()
</script>

<template>
  <div class="rail-frame" :class="{offer:screen?.other||screen?.crossed}">
    <template v-if="!mask&&screen?.visible">
      <header><b>{{screen.title}}</b><small>{{screen.sku}}</small></header>
      <div class="ticket-price">
        <span class="numeral">{{money(screen.price,screen.currency,true)}}</span>
        <small>/ {{measures[screen.unit]}}</small>
        <span class="grow"/>
        <small v-if="screen.other" class="next-line">会员 {{screen.other}}</small>
        <del v-else-if="screen.crossed">{{money(screen.crossed,screen.currency)}}</del>
      </div>
      <footer><span>{{screen.tail||screen.currency}}</span><span>第 {{screen.printing}} 版</span></footer>
    </template>
    <p v-else>{{mask||(screen?'已摘牌':'空白夹条')}}</p>
  </div>
</template>

<style scoped>
.rail-frame {
  display:grid;align-content:space-between;gap:6px;min-height:105px;
  border:2px solid #526564;border-radius:5px;padding:9px 12px;
  background:#f6f7ef;color:#1e2c2b;box-shadow:0 1px 0 #334746,inset 0 0 0 2px #fff;
}
header,footer,.ticket-price { display:flex;align-items:baseline;gap:7px;justify-content:space-between }
header b,footer span:first-child { min-width:0;overflow:hidden;white-space:nowrap;text-overflow:ellipsis }
header small { font-family:var(--font-ref);font-size:11px }
footer,.ticket-price small { font-size:12px;color:#435451 }
footer span:last-child { flex-shrink:0 }
.numeral { font:600 28px/1 var(--font-number);letter-spacing:-.6px }
.offer .numeral { color:#a72c28 }
.ticket-price { flex-wrap:wrap }
.ticket-price .next-line { font-weight:650;color:#a72c28 }
p { margin:auto;align-self:center;color:var(--quiet) }
.rail-frame:has(p) { align-content:center;border-color:#acbbb7;background:#f4f6f4;box-shadow:none }
</style>
