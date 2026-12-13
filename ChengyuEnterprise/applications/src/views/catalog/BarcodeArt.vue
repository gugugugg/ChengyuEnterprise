<script setup lang="ts">
import { computed } from 'vue'

const props=defineProps<{code:string}>()
// 商品码左侧区使用奇偶两套编码，首位由六个左侧字符的组合表示。
const digit=[
  '0001101','0011001','0010011','0111101','0100011',
  '0110001','0101111','0111011','0110111','0001011',
]
const pattern=[
  'LLLLLL','LLGLGG','LLGGLG','LLGGGL','LGLLGG',
  'LGGLLG','LGGGLL','LGLGLG','LGLGGL','LGGLGL',
]
function bits(n:number,mode:string) {
  const seq=digit[n]
  if (mode==='L') return seq
  const right=Array.from(seq,d=>d==='1'?'0':'1')
  return mode==='R'?right.join(''):right.reverse().join('')
}
function encode(code:string) {
  if (!/^\d{13}$/.test(code)) return ''
  const numbers=Array.from(code,Number)
  const checksum=numbers.reduce((s,d,i)=>s+d*(i%2?3:1),0)
  if (checksum%10!==0) return ''
  const left=pattern[numbers[0]]
  const a=numbers.slice(1,7).map((n,i)=>bits(n,left[i])).join('')
  const b=numbers.slice(7).map(n=>bits(n,'R')).join('')
  return '101'+a+'01010'+b+'101'
}
const path=computed(()=>Array.from(encode(props.code),(d,i)=>{
  if (d==='0') return ''
  const height=(i<3||i>91||(i>=45&&i<=49))?27:24
  return 'M'+(i+11)+' 0h1v'+height+'h-1Z'
}).join(''))
</script>

<template>
  <svg
    v-if="path" viewBox="0 0 113 28" width="190" height="47" aria-hidden="true"
    shape-rendering="crispEdges" xmlns="http://www.w3.org/2000/svg"
  >
    <path :d="path" fill="#000"/>
  </svg>
</template>
