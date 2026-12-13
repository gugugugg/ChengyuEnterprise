<script lang="ts" setup>
import { Building2, ShoppingBasket, Warehouse } from 'lucide-vue-next'
import type { Role } from '@/core/station'

defineProps<{selected: Role}>()
defineEmits<{change:[role:Role]}>()
const points = [
  {id: 'pos' as Role, title:'门店', left: 19.7, top: 42, icon:ShoppingBasket},
  {id: 'warehouse' as Role, title:'仓库', left: 84.4, top: 35.5, icon:Warehouse},
  {id: 'hq' as Role, title:'总部', left: 48, top: 6.5, icon:Building2},
]
const trees = [
  [73,347,.78], [104,364,.7], [131,374,.62], [172,396,.45],
  [251,234,.62], [280,216,.54], [312,206,.68], [346,196,.45],
  [533,209,.64], [563,226,.54], [577,239,.66], [824,347,.54],
  [781,378,.68], [738,401,.54], [537,499,.6], [501,521,.7],
  [464,537,.55], [423,540,.6], [398,527,.48], [323,490,.62]
]
</script>

<template>
  <div class="harbour" :data-role="selected">
    <svg viewBox="0 0 900 630" role="img" aria-label="江湾店、配送仓和集团总部临水相连">
      <defs>
        <linearGradient id="glass-west" x2=".65" y2="1">
          <stop stop-color="#aacdcf" />
          <stop offset="1" stop-color="#427c8a" />
        </linearGradient>
        <linearGradient id="glass-south" x2=".2" y2="1">
          <stop stop-color="#548e9c" />
          <stop offset="1" stop-color="#2c6171" />
        </linearGradient>
        <linearGradient id="stone-west" x2="0" y2="1">
          <stop stop-color="#e9f2f2" />
          <stop offset="1" stop-color="#bacfd1" />
        </linearGradient>
        <linearGradient id="shop-west" x2="0" y2="1">
          <stop stop-color="#fdf6e4" />
          <stop offset="1" stop-color="#ffdfae" />
        </linearGradient>
        <g id="tree">
          <ellipse rx="27" ry="10" cy="-2" cx="9" fill="#254c53" opacity=".16" />
          <path d="M-2 0v-48h6V0Z" fill="#57736d" />
          <path d="M0-80C-12-80-21-60-21-40Q-21-17 0-17Q23-17 23-39C23-61 11-80 0-80" fill="#549b87"/>
          <path d="M0-80C-12-80-21-60-21-40Q-21-26-11-20Q7-27 7-53Q5-74 0-80" fill="#82bda1" />
          <path d="M-11-52Q-11-60-5-66" fill="none" stroke="#b0d8b8" stroke-width="4" stroke-linecap="round"/>
        </g>
        <g id="lamp">
          <path d="M0 0v-36l10-5" stroke="#607a7f" stroke-width="2.2" fill="none" />
          <path d="m8-40 7-4 3 2-7 5Z" fill="#f4f7ec" />
          <ellipse cy="1" rx="3.5" ry="2" fill="#4b6f76" />
        </g>
        <g id="carton">
          <path d="m0 0 15-8 15 8-15 8Z" fill="#f3d6a4" />
          <path d="m0 0 15 8v16L0 16Z" fill="#d2ab72" />
          <path d="m15 8 15-8v16l-15 8Z" fill="#b08352" />
          <path d="m7-4 15 8v6" fill="none" stroke="#fbebcb" stroke-width="3" />
        </g>
        <g id="wheel">
          <ellipse rx="6.5" ry="9" fill="#233f48" />
          <ellipse rx="3.1" ry="4.8" fill="#aac4c7" />
        </g>
        <g id="van">
          <path d="M1 6 74-31 122-6 48 30Z" fill="#234755" opacity=".2" />
          <path d="M1-7 1-24l12-13 16-8 41 21v26L43 17Z" fill="#f6faf7" />
          <path d="m43 17 27-15v-26L54-15l-11 13Z" fill="#b7cdd0" />
          <path d="m3-25 11-10 38 19L41-4Z" fill="#3b707c" />
          <path d="m48-5 9-10 10-5v11L49 1Z" fill="#6297a2" />
          <path d="m1-13 42 21v5L1-8Z" fill="#138179" />
          <path d="m1-7 42 21v6L1-1Z" fill="#466671" />
          <path d="m5-16 7 4m19 9 7 4" stroke="#ffbd66" stroke-width="4" />
          <path d="m28-46 48-25 46 23-49 25Z" fill="#f3f8f7" />
          <path d="m28-46 45 23v26L28-20Z" fill="#dde9e8" />
          <path d="m73-23 49-25v32L73 9Z" fill="#9dbbc1" />
          <path d="m73 0 49-25v6L73 6Z" fill="#137e7b" />
          <path d="m87-14 7-4 5-13 6-3-9 19-9 5Z" fill="#e3f3e9" />
          <use href="#wheel" x="55" y="13" />
          <use href="#wheel" x="109" y="-12" />
          <path d="m43 17 4-2m17-9 36-18m15-7 7-3" stroke="#4c6d72" stroke-width="4" />
        </g>
        <g id="store-door">
          <path d="M0 0h35v58H0Z" fill="#edf5ef" />
          <path d="M3 3h29v53H3Z" fill="url(#shop-west)" />
          <path d="M6 9h23M6 18h23M6 27h23M6 36h23M6 45h23" stroke="#ba8556" stroke-width="2.7" />
          <path d="M8 5h7m5 7h5m-14 9h6m6 8h5M8 40h7" stroke="#75aba1" stroke-width="4" />
          <path d="M3 3h29L3 40Z" fill="#fff" opacity=".28" />
        </g>
        <g id="awning">
          <path d="M0 0h20l-14 19h-20Z" fill="#138078"/>
          <path d="M0 0h9L-5 19h-9Z" fill="#fcf9f1"/>
          <path d="M-14 19H6v7h-20Z" fill="#106965"/>
          <path d="M-14 19h9v7h-9Z" fill="#e4ede7"/>
        </g>
        <g id="bay">
          <path d="M0 0h36v56H0Z" fill="#416f7e"/>
          <path d="M3 3h30v53H3Z" fill="#759baa"/>
          <path d="M4 9h28M4 15h28M4 21h28M4 27h28M4 33h28M4 39h28M4 45h28" stroke="#bed1d4" stroke-width="1.8" />
          <path d="M3 48h30v7H3Z" fill="#214b5e"/>
        </g>
        <g id="mark">
          <path d="M0 23h9L19 0h9L15 29H3Z" fill="currentColor"/>
          <path d="M20 29 26 15 34 29Z" fill="#84d2b8"/>
        </g>
      </defs>
      <g stroke="#a2cecc" stroke-width="1.2" fill="none" opacity=".68" stroke-linecap="round">
        <path d="M20 425 359 595m99 15 428-221M0 446l196 98m397 31 311-154M33 286l152-76m477 3 184 92" />
        <path d="m66 470 43 22m80 16 79 40m100 46 42 20m120-18 72-35m75-52 92-47m3-10 103-53" stroke-width="3.5"/>
        <path d="M51 404 365 561M536 150l134 67m-261-49 101-50m-365 83 175-88" stroke-dasharray="4 10"/>
      </g>
      <g opacity=".17" fill="#467b83">
        <path d="M47 375 463 167 866 370 445 590Z"/>
      </g>
      <path d="M38 348 443 555 849 348v22L444 574 38 369Z" fill="#8bb4b8" />
      <path d="M38 348 443 555v19L38 369Z" fill="#bacecb" />
      <path d="M38 348 442 146 849 348 443 555Z" fill="#f4f5ee" />
      <path d="M47 348 442 151 839 348 443 549Z" fill="#c5d5d5" />
      <path d="m79 343 208-104 219 110-205 107Z" fill="#e7eeea" />
      <path d="M302 228 455 151l120 60-154 78Z" fill="#e7eeea" />
      <path d="M497 299 667 214l155 83-165 82Z" fill="#e7eeea"/>
      <path d="M400 491 503 439l94 46-104 52Z" fill="#d3e3d8"/>
      <path d="M65 347 297 463 505 357 422 314 597 226" fill="none" stroke="#97b2b6" stroke-width="21"/>
      <path d="m88 345 210 105 180-92-88-44 185-94" fill="none" stroke="#eef5f0" stroke-width="2" />
      <path d="M65 347 297 463 505 357 422 314 597 226m-93 132 148 76" stroke="#f6f6eb" stroke-width="2.4" stroke-dasharray="15 9" fill="none"/>
      <path d="M304 476 445 548 818 359m-473 116 157-79 110 53" stroke="#94afb4" stroke-width="19" fill="none" />
      <path d="M304 476 445 548 818 359m-473 116 157-79 110 53" stroke="#efeee1" stroke-width="1.8" stroke-dasharray="12 10" fill="none" />
      <use v-for="([x,y,s],i) of trees.slice(4,11)" :key="i" href="#tree" :transform="'translate('+x+' '+y+') scale('+s+')'" />
      <g id="headquarters" class="building">
        <path d="m308 230 121 62 134-70-116-58Z" fill="#417077" opacity=".28"/>
        <path d="M310 186 428 245 534 192v31L428 277 310 218Z" fill="#77a6b0" />
        <path d="M310 186 428 245v32L310 218Z" fill="#c8dbd9" />
        <path d="M310 186 415 132 534 192 428 245Z" fill="#f9fbf9" />
        <g transform="matrix(1 .5 0 1 327 94)">
          <rect width="101" height="144" fill="url(#glass-west)" />
          <path d="M22 0 18 144H4V0ZM97 0 53 144H15L60 0Z" fill="#e7fbf4" opacity=".26"/>
          <path v-for="n in 7" :key="'rail'+n" :d="'M0 '+n*18+'h101'" stroke="#e2f3ef" stroke-width="4.5"/>
          <path v-for="n in 9" :key="'mullion'+n" :d="'M'+n*10+' 0v144'" stroke="#d7e8e8" stroke-width="1.5"/>
        </g>
        <g transform="matrix(1 -.5 0 1 428 144.5)">
          <rect width="89" height="144" fill="url(#glass-south)"/>
          <path v-for="n in 7" :key="'rail'+n" :d="'M0 '+n*18+'h89'" stroke="#add1d5" stroke-width="4.5"/>
          <path v-for="n in 8" :key="'mullion'+n" :d="'M'+n*10+' 0v144'" stroke="#9dc6c9" stroke-width="1.5"/>
          <rect width="27" height="144" x="48" fill="#326b76" />
          <use href="#mark" color="#fff" transform="translate(52 101) scale(.56)"/>
        </g>
        <path d="M327 94 416 49 517 100l-89 44.5Z" fill="#d2e1df" stroke="#f9fbf8" stroke-width="4" />
        <path d="m363 88 51-25 54 27-51 26Z" fill="#a8c6c8" />
        <path d="m363 77 54 27v12l-54-28Z" fill="#eaf0e8" />
        <path d="m417 104 51-26v12l-51 26Z" fill="#85adb1" />
        <path d="m363 77 51-25 54 26-51 26Z" fill="#fcfdf8" />
        <path d="M383 63V24m11 36V36" stroke="#71989d" stroke-width="2" />
        <path d="M319 226 428 280l99-50v8l-99 51-109-55Z" fill="#b1c7c8"/>
        <path d="M319 226 428 280l99-50" stroke="#f2f4eb" stroke-width="4" fill="none"/>
      </g>
      <use href="#tree" transform="translate(503 289) scale(.8)"/>
      <use href="#tree" transform="translate(526 281) scale(.58)"/>
      <g class="building" id="warehouse">
        <path d="m515 324 145 78 157-77-122-68Z" fill="#437781" opacity=".22"/>
        <g transform="matrix(1 .5 0 1 530 240)">
          <rect width="122" height="80" fill="url(#stone-west)" />
          <path d="M0 20h123" stroke="#e99051" stroke-width="7"/>
          <use href="#bay" transform="translate(8 31) scale(.87)" />
          <use href="#bay" transform="translate(45 31) scale(.87)" />
          <use href="#bay" transform="translate(82 31) scale(.87)" />
          <path d="M0 80h122" stroke="#9cafb2" stroke-width="5" />
        </g>
        <g transform="matrix(1 -.5 0 1 652 301)">
          <path d="M0 0 70-25 143 0v80H0Z" fill="#7ba7b2" />
          <path d="M0 20h143" stroke="#db7039" stroke-width="7"/>
          <path v-for="n in 16" :key="n" :d="'M'+n*8.5+' 25v55'" stroke="#6996a4" stroke-width="2"/>
          <rect x="40" y="31" width="65" height="29" fill="#2f6a7a" />
          <text x="72" y="52" font-size="18" font-family="Bahnschrift,Arial" text-anchor="middle" fill="white">WH 01</text>
        </g>
        <path d="m525 239 74-62 128 62-75 66Z" fill="#fff" />
        <path d="m525 239 74-62 128 62-75 66Z" fill="#d6e5e6" stroke="#f9fcfa" stroke-width="2"/>
        <path d="m599 177 75 11 125 43-72 8Z" fill="#9bbbc2"/>
        <path d="m599 177 73 13 127 45-72 4Z" fill="#a7c3ca"/>
        <path d="m599 177 73-11 127 68-72 5Z" fill="#a5c2c9"/>
        <path v-for="i in 14" :key="'rib'+i" :d="'M'+(526+i*8.3)+' '+(239+i*4.2)+'l73-62 70-10'" fill="none" stroke="#f3f8f6" stroke-width="2" opacity=".7"/>
        <path d="M525 239 652 303 727 240 799 234" stroke="#f8fbf7" stroke-width="4" fill="none"/>
        <path d="m520 324 122 62 12-6v5l-12 7-123-63Z" fill="#89a9a9"/>
        <use href="#carton" x="599" y="352"/>
        <use href="#carton" x="627" y="366"/>
        <use href="#carton" x="627" y="350"/>
      </g>
      <use href="#van" transform="translate(491 386) scale(.74)"/>
      <use href="#lamp" transform="translate(746 392) scale(.88)" />
      <g class="building" id="retail">
        <path d="M127 363 292 452 466 361 299 288Z" fill="#326369" opacity=".25"/>
        <path d="m135 345 157 81 154-78v10l-154 81-157-84Z" fill="#91aeb3"/>
        <path d="m129 349 163 83 157-82v7l-157 84-163-84Z" fill="#e5eee8"/>
        <g transform="matrix(1 .5 0 1 143 272)">
          <path d="M0 0h149v80H0Z" fill="#ebf0eb"/>
          <use href="#store-door" x="5" y="22"/>
          <use href="#store-door" x="40" y="22"/>
          <use href="#store-door" x="109" y="22"/>
          <rect width="31" height="57" x="76" y="22" fill="#20596b" />
          <path d="M91 26v53M77 76h28" stroke="#94c7cd" stroke-width="2"/>
          <path d="M85 53v9m12-9v9" stroke="#fff" stroke-width="1.8"/>
          <path d="M0 0h150v25H0Z" fill="#12636b" />
          <use href="#mark" color="white" transform="translate(31 3) scale(.6)"/>
          <text x="56" y="18" font-size="15" font-weight="700" fill="#fff" letter-spacing="1.4">澄屿百货</text>
          <use v-for="i in 7" :key="'shade'+i" href="#awning" :x="i*20-14" y="24"/>
        </g>
        <g transform="matrix(1 -.5 0 1 292 346)">
          <rect width="148" height="80" fill="#b9d3d1"/>
          <path d="M0 0h148v25H0Z" fill="#084e5e" />
          <path d="M8 31H140v39H8Z" fill="#5e94a2"/>
          <path v-for="i in 6" :key="i" :d="'M'+(8+i*19)+' 31v40'" stroke="#c7dada" stroke-width="3" />
          <path d="M11 32h30L21 68H11ZM51 32h25L56 68H36Z" fill="#def0e8" opacity=".24"/>
          <path d="M6 76h140" stroke="#749e9e" stroke-width="5"/>
        </g>
        <path d="M139 270 292 346 445 270 291 193Z" fill="#f6f8f4" />
        <path d="m163 270 128-64 129 64-128 64Z" fill="#d9e7e4" />
        <g v-for="i in 4" :key="'roof'+i" :transform="'translate('+(175+i*24)+' '+(254-i*12)+')'">
          <path d="m0 0 15-8 88 44-15 8Z" fill="#f9fbf7"/>
          <path d="m0 0 88 44v5L0 5Z" fill="#98babe"/>
          <path d="m88 44 15-8v5l-15 8Z" fill="#7fa4aa"/>
        </g>
        <path d="M137 269 292 346 446 269" fill="none" stroke="#fff" stroke-width="5"/>
      </g>
      <g>
        <use v-for="([x,y,s],i) of [...trees.slice(0,4),...trees.slice(11)]" :key="'edge'+i" href="#tree" :transform="'translate('+x+' '+y+') scale('+s+')'"/>
        <use href="#tree" transform="translate(383 412) scale(.61)"/>
        <use href="#tree" transform="translate(403 399) scale(.52)"/>
        <use href="#lamp" x="355" y="436" />
        <use href="#lamp" x="465" y="479" />
        <use href="#lamp" x="597" y="432" />
        <use href="#van" transform="translate(431 471) scale(.7)" />
        <path d="m372 485 39-19 17 8-40 20Z" fill="#e2e7df"/>
        <path v-for="n in 5" :key="'walk'+n" :d="'M'+(370+n*7.4)+' '+(484-n*3.7)+'l17 8'" stroke="#99b0b6" stroke-width="3"/>
        <path d="M49 360 444 558 844 355" fill="none" stroke="#f3f7f1" stroke-width="3.5" />
      </g>
    </svg>
    <button
      v-for="p in points" :key="p.id"
      type="button"
      class="pin"
      :class="p.id"
      :style="{left: p.left + '%', top: p.top + '%'}"
      :aria-pressed="selected === p.id"
      :aria-label="'选择' + p.title"
      @click="$emit('change',p.id)"
    >
      <component :is="p.icon" :size="15" />
      {{ p.title }}
    </button>
  </div>
</template>

<style scoped>
.harbour {
  width: 100%;
  position: relative;
}
.harbour > svg {
  display: block;
  width: 100%;
  height: auto;
  overflow: visible;
}
.pin {
  position: absolute;
  transform: translate(-50%,-100%);
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 5px;
  padding: 7px 11px;
  background: rgb(255 255 255 / 95%);
  border: 1px solid rgb(96 138 144 / 25%);
  border-radius: 7px;
  box-shadow: 0 3px 8px rgb(17 72 79 / 12%);
  color: var(--port);
  font-size: 13px;
  line-height: 1.25;
  font-weight: var(--strong);
  white-space: nowrap;
}
.pin::after {
  position: absolute;
  content: "";
  top: 100%;
  width: 0;
  height: 0;
  border: 6px solid transparent;
  border-top-color: white;
  transition: border-top-color .15s;
}
.pin:hover, .pin[aria-pressed=true] {
  color: white;
  background: var(--port);
}
.pin:hover::after, .pin[aria-pressed=true]::after {
  border-top-color: var(--port);
}
.pin.pos { left: 12% }
@media(max-width:890px) {
  .pin { font-size: 12px; padding: 5px 8px }
}
</style>
