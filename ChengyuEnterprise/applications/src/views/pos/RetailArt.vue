<template>
  <svg class="retail-art" aria-hidden="true" focusable="false" width="0" height="0">
    <defs>
      <linearGradient id="peel" x1="0" y1="0" x2=".6" y2="1">
        <stop stop-color="#f58d5a"/><stop offset=".56" stop-color="#dd503a"/><stop offset="1" stop-color="#b53634"/>
      </linearGradient>
      <linearGradient id="cold" x1="0" y1="0" x2="1" y2="0">
        <stop stop-color="#c5dfdf"/><stop offset=".32" stop-color="#fff"/><stop offset=".65" stop-color="#edf7f6"/><stop offset="1" stop-color="#9bbbbf"/>
      </linearGradient>
      <linearGradient id="toast" x1="0" y1="0" x2=".15" y2="1">
        <stop stop-color="#ffcd73"/><stop offset="1" stop-color="#b55c28"/>
      </linearGradient>
      <path id="jar" d="M21 9H35V16C35 21 42 22 43 29V52Q43 58 37 58H19Q13 58 13 52V29C14 22 21 21 21 16Z" fill="url(#cold)" stroke="#9dbdbe" stroke-width="1"/>
      <g id="milk">
        <use href="#jar"/>
        <rect x="19" y="4" width="18" height="8" rx="2" fill="#35769c"/>
        <path d="M14 31Q29 35 42 31V47Q27 51 14 47Z" fill="#4688ae"/>
        <path d="M14 42L22 38L27 40L33 37L42 43V47Q27 51 14 47Z" fill="#d2eadf"/>
        <path d="M14 45Q22 41 28 44T42 43V47Q27 51 14 47Z" fill="#31947a"/>
        <path d="M23 15Q23 21 18 25" fill="none" stroke="#fff" stroke-width="2.8" stroke-linecap="round"/>
        <path d="M21 6H35" stroke="#7db5d0" stroke-width="2"/>
      </g>
      <g id="water">
        <use href="#jar" transform="translate(4) scale(.85 1)"/>
        <rect x="20.5" width="14" height="8" y="4" rx="2" fill="#78acc7"/>
        <path d="M16 29Q27 32 39 29V44Q27 48 16 44Z" fill="#76bdcd"/>
        <path d="M16 40L25 33L29 37L33 35L39 39V44Q26 48 16 44Z" fill="#d9efee"/>
        <path d="M17 49Q27 52 38 49M17 53Q27 56 38 53" fill="none" stroke="#9bc9d7" stroke-width="1.7"/>
      </g>
      <g id="soda">
        <use href="#jar" transform="translate(3) scale(.9 1)"/>
        <path d="M16 28Q28 30 41 28V53Q41 57 36 57H21Q16 57 16 52Z" fill="#efa8a0"/>
        <rect x="20" y="4" width="17" height="7" rx="2" fill="#e36f71"/>
        <path d="M16 32Q26 36 41 32V49Q27 54 16 49Z" fill="#fff0d9"/>
        <circle cx="28" cy="42" r="6" fill="#f5847b"/>
        <path d="M27 37Q27 31 34 33Q33 37 27 37" fill="#5f9f74"/>
        <path d="M21 27V54" stroke="white" opacity=".45" stroke-width="2" stroke-linecap="round"/>
      </g>
      <g id="tea">
        <use href="#jar" transform="translate(4) scale(.85 1)"/>
        <path d="M16 28Q28 31 39 28V52Q39 57 35 57H20Q16 57 16 53Z" fill="#a26932"/>
        <rect x="20" y="4" width="16" height="7" rx="2" fill="#406853"/>
        <path d="M16 30Q26 34 39 30V49Q27 53 16 49Z" fill="#698a56"/>
        <path d="M16 45Q22 40 27 42T39 38V49Q28 53 16 49Z" fill="#316449"/>
        <path d="M26 32V49H31V32Z" fill="#f8e8bd"/>
      </g>
      <g id="loaf">
        <path d="M23 17C21 11 25 7 32 7H40Q53 8 51 21L49 43Q49 47 43 50L28 56L13 40Z" fill="#bc7334"/>
        <path d="M8 24Q6 14 19 10Q30 5 43 11L47 18L45 42L32 54L9 46Z" fill="url(#toast)"/>
        <path d="M8 24Q3 14 16 13Q28 11 36 16Q44 20 39 29L36 52Q35 57 29 56L10 52Q6 51 7 46Z" fill="#bf7134"/>
        <path d="M11 25Q6 15 19 16Q39 17 36 27L33 52L10 49Z" fill="#ffdfa0"/>
        <path d="M8 37L35 42L50 34V43L35 51L8 46Z" fill="#116a67"/>
        <path d="M15 42L29 45" stroke="#fff4cf" stroke-width="2.6"/>
        <path d="M22 11Q32 8 41 15M29 8Q43 6 47 13" fill="none" stroke="#ffcd7b" stroke-width="2"/>
      </g>
      <g id="croissant">
        <path d="M4 47Q4 15 26 14Q50 13 52 48Q40 39 28 39Q16 39 4 47Z" fill="url(#toast)"/>
        <path d="M10 38Q2 32 10 25L24 33L18 44Z" fill="#d98b37"/>
        <path d="M45 39Q54 31 44 24L32 33L38 44Z" fill="#d98b37"/>
        <path d="M12 25Q10 16 19 14L30 37L21 42Z" fill="#f3b752"/>
        <path d="M44 25Q46 16 37 14L26 37L35 42Z" fill="#f3b752"/>
        <path d="M18 17Q18 8 29 9Q40 9 38 18L33 38H23Z" fill="url(#toast)"/>
        <path d="M22 17Q24 12 31 13M14 24L15 20M42 24L40 20" fill="none" stroke="#ffe39c" stroke-width="2.6" stroke-linecap="round"/>
      </g>
      <g id="apple">
        <path d="M29 19Q25 10 30 5" fill="none" stroke="#755132" stroke-width="3" stroke-linecap="round"/>
        <path d="M29 15Q32 3 45 8Q41 17 29 15" fill="#5d9456"/>
        <path d="M28 18C12 9 4 21 7 35Q13 59 23 55Q28 53 32 55Q45 58 49 33Q52 11 28 18" fill="url(#peel)"/>
        <path d="M12 31Q11 22 19 21" fill="none" stroke="#ffba8f" stroke-width="4" stroke-linecap="round"/>
        <path d="M37 48L41 43" stroke="#ba3c37" stroke-width="3" stroke-linecap="round"/>
      </g>
      <g id="citrus">
        <circle cx="29" cy="35" r="21" fill="#d97921"/><circle cx="27" cy="33" r="20" fill="#f8a231"/>
        <path d="M25 17Q34 3 46 12Q37 21 25 17" fill="#54834b"/>
        <path d="M24 15Q25 7 18 6" fill="none" stroke="#63874a" stroke-width="3" stroke-linecap="round"/>
        <path d="M13 29Q14 24 19 22" fill="none" stroke="#ffd789" stroke-width="3.5" stroke-linecap="round"/>
        <path d="M34 40h2M39 36h2M38 44h2M31 45h1" stroke="#da7f22" stroke-width="2"/>
      </g>
      <g id="rice">
        <path d="M12 8L45 6L44 18Q54 35 48 54Q31 60 8 55Q4 33 13 17Z" fill="#d5bd8b"/>
        <path d="M12 8L41 7L40 18Q47 41 42 55Q25 59 8 54Q3 35 13 17Z" fill="#f2dfb7"/>
        <path d="M11 10L45 8" stroke="#8d6039" stroke-width="2"/>
        <path d="M8 40Q26 43 43 37L43 53Q24 57 8 53Z" fill="#448568"/>
        <path d="M17 38Q17 21 24 21Q33 22 33 38Z" fill="#fffbec"/>
        <path d="M25 27V36M18 31H32M20 36L29 27M29 36L20 27" stroke="#aa7137" stroke-width="1.7"/>
        <path d="M15 46H33" stroke="#f6e9bc" stroke-width="3"/>
      </g>
      <g id="coffee">
        <path d="M9 14L39 10L47 14V52L38 57L9 53Z" fill="#583d33"/>
        <path d="M9 14L38 17V57L9 53Z" fill="#895848"/>
        <path d="M9 14L20 9L47 13L38 17Z" fill="#ae765a"/>
        <path d="M12 20L34 22V43L12 40Z" fill="#f9e6be"/>
        <ellipse cx="23" cy="31" rx="5" ry="7" fill="#74473a" transform="rotate(33 23 31)"/>
        <path d="M18 36Q19 30 23 31T28 26" stroke="#f9e6be" stroke-width="1.4" fill="none"/>
        <path d="M15 46L30 48" stroke="#cda681" stroke-width="2"/>
      </g>
      <g id="fish">
        <g transform="rotate(-17 28 32)">
          <rect x="4" y="13" width="49" height="39" rx="6" fill="#789b9d"/>
          <rect x="3" y="10" width="49" height="38" rx="6" fill="#cbdcda"/>
          <rect x="7" y="14" width="41" height="30" rx="4" fill="#eff6f2"/>
          <path d="M11 18Q33 12 45 31L41 38Q25 42 9 36Z" fill="#f68765"/>
          <path d="M12 19L17 27L14 36M17 18L23 26L21 37M24 18L30 26L28 38M31 22L37 28L35 38" stroke="#ffd7ae" stroke-width="2" fill="none"/>
          <path d="M9 40H23" stroke="#517d74" stroke-width="4"/>
        </g>
      </g>
      <g id="yogurt">
        <path d="M8 20H49L43 51Q28 59 13 51Z" fill="url(#cold)" stroke="#b1c3d6"/>
        <path d="M10 27Q26 33 47 27L44 45Q29 51 12 45Z" fill="#6975aa"/>
        <ellipse cx="28" cy="20" rx="23" ry="7" fill="#535d96"/>
        <ellipse cx="28" cy="18" rx="23" ry="7" fill="#8c90c2"/>
        <path d="M18 15H35M20 18H32" stroke="#f2ebda" stroke-width="2"/>
        <circle cx="25" cy="38" r="6" fill="#304974"/><circle cx="34" cy="39" r="5" fill="#243864"/>
        <path d="M31 35Q29 28 23 29Q24 35 31 35" fill="#b3d195"/>
      </g>
      <g id="eggs">
        <path d="M4 27L44 20L53 31L49 47L14 51L4 40Z" fill="#aa9372"/>
        <path d="M5 29L43 24L51 32L49 44L14 49L6 39Z" fill="#d6bd8b"/>
        <ellipse v-for="x in [11,23,35]" :key="x" :cx="x" :cy="29-x/6" rx="7" ry="10" fill="#d48653"/>
        <ellipse v-for="x in [19,31,43]" :key="x" :cx="x" :cy="35-x/6" rx="7" ry="10" fill="#f1c28f"/>
        <path d="M4 29L15 37L53 31L51 39L15 45L4 36Z" fill="#efe1c1"/>
        <path d="M14 22L24 20L34 34V46L24 47V36Z" fill="#539677"/>
      </g>
      <g id="paper">
        <path d="M5 20L21 12L51 19V47L36 55L5 47Z" fill="#81b6bb"/>
        <path d="M5 20L36 27V55L5 47Z" fill="#acd6d4"/>
        <path d="M5 20L21 12L51 19L36 27Z" fill="#d9ece4"/>
        <path d="M18 19L36 22" stroke="#639597" stroke-width="3" stroke-linecap="round"/>
        <path d="M22 20L16 11Q24 5 32 11Q37 14 43 11L33 21Z" fill="#fcfffa" stroke="#d3e1dd"/>
        <path d="M7 31L34 37V46L7 39Z" fill="#faf9e6"/>
        <path d="M11 37L24 40" stroke="#528a90" stroke-width="2"/>
      </g>
      <g id="cookies">
        <g v-for="(p,i) in [[31,24],[23,37]]" :key="i" :transform="'translate('+p.join(' ')+')'">
          <circle cy="3" r="18" fill="#85502f"/>
          <circle r="18" fill="#d89854"/>
          <circle cy="-1.5" r="16" fill="#e6af67"/>
          <path d="M-10-5L-8-9L-4-7L-6-3ZM0 0L3-4L6-3L4 1ZM-5 5L-3 9L-8 10L-10 7ZM9 6L8 10L4 9L5 6ZM2-9L5-12L8-9L6-6Z" fill="#613e32"/>
        </g>
      </g>
      <g id="nori">
        <path d="M10 9H46L44 18Q50 33 44 46L46 56H10L12 46Q6 36 12 18Z" fill="#366653"/>
        <path d="M11 12H45M11 53H45" stroke="#8fa66b" stroke-width="2"/>
        <path d="M18 19H38V35H18Z" fill="#efe6bf"/>
        <path d="M21 24H35M23 28H32" stroke="#527866" stroke-width="2"/>
        <path d="M16 37L28 34L37 45L24 49Z" fill="#182f2b"/>
        <circle cx="40" cy="43" r="5" fill="#e4964b"/>
      </g>
      <g id="broccoli">
        <path d="M23 58L19 33L9 25L14 20L27 36L39 21L45 27L35 38L32 58Z" fill="#9dbd5f"/>
        <path d="M31 55L34 35L44 26M26 42L27 28" stroke="#72a659" stroke-width="3" fill="none"/>
        <circle cx="17" cy="21" r="11" fill="#43804d"/>
        <circle cx="33" cy="17" r="11" fill="#558943"/>
        <circle cx="42" cy="26" r="10" fill="#33734a"/>
        <circle cx="27" cy="27" r="12" fill="#64994b"/>
        <circle cx="11" cy="30" r="8" fill="#5c9546"/>
        <path d="M22 22Q24 19 28 20M37 25Q38 22 42 22M11 17L15 14" fill="none" stroke="#98bb68" stroke-width="3" stroke-linecap="round"/>
      </g>
      <g id="bag">
        <path d="M21 25L22 14Q25 2 33 9Q37 14 36 23" stroke="#307673" stroke-width="3" fill="none"/>
        <path d="M6 22L18 18L50 23L52 50L40 56L5 51Z" fill="#37776e"/>
        <path d="M6 22L38 26L40 56L5 51Z" fill="#68a690"/>
        <path d="M6 22L18 18L50 23L38 26Z" fill="#bfdbc5"/>
        <path d="M14 26Q14 5 22 9Q30 10 30 28" stroke="#205754" stroke-width="3" fill="none"/>
        <path d="M13 42H18L23 33H27L21 45H14ZM24 45L27 39L30 45Z" fill="#eff6df"/>
      </g>
      <g id="noodles">
        <path d="M6 20H51L45 52Q27 59 11 51Z" fill="#b84b2d"/>
        <path d="M8 29Q29 34 49 29L46 43Q29 48 10 43Z" fill="#f6c56f"/>
        <path d="M16 34L38 35M19 38L31 39" stroke="#9a462b" stroke-width="2.5"/>
        <ellipse cx="28" cy="20" rx="24" ry="8" fill="#e88644"/>
        <ellipse cx="28" cy="18" rx="24" ry="8" fill="#da5432"/>
        <path d="M14 15Q26 20 42 16M18 20Q27 23 34 21" fill="none" stroke="#ffcf82" stroke-width="2"/>
      </g>
      <g id="cream">
        <path d="M13 55V21L20 11V6H34V11L43 20V53L33 58Z" fill="#c7b7d7"/>
        <path d="M13 21L33 24V58L13 55Z" fill="#f1e5ea"/>
        <path d="M13 21L20 11L37 13L33 24Z" fill="#8b77a9"/>
        <path d="M33 24L37 13L43 20Z" fill="#9c8abd"/>
        <path d="M13 29L33 32V44L13 42Z" fill="#80699d"/>
        <path d="M16 35L30 37M18 39L25 40" stroke="#fffce5" stroke-width="2"/>
        <path d="M21 9H33" stroke="#8f74ad" stroke-width="3"/>
      </g>
    </defs>
  </svg>
</template>

<style scoped>
.retail-art { position:absolute; pointer-events:none }
</style>
