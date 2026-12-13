import { createApp } from 'vue'
import { createRouter, createWebHashHistory } from 'vue-router'
import { workstations } from './shell/navigator'
import { activate, workstation } from './core/station'
import { showError } from './core/notices'
import App from './App.vue'
import Entry from './shell/Entry.vue'
import './styles/base.css'
import './styles/actions.css'
import './styles/forms.css'
import './styles/pages.css'
import './styles/offices.css'

const views = import.meta.glob('./views/*/*.vue')
const routes = workstations.map(entry => ({
  path: entry.path,
  component: views['./views/' + entry.view + '.vue'],
  meta: { label: entry.name, role: entry.role },
}))
const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    {path: '/', component: Entry},
    ...routes,
    {path: '/:rest(.*)*', redirect: '/'},
  ],
  scrollBehavior: () => ({ top: 0 }),
})
router.afterEach((to, _from, failure) => {
  if (failure) return
  const entry = workstations.find(item => item.path === to.path)
  if (entry && entry.role !== workstation.role) activate(entry.role, workstation.operators[entry.role])
  document.title = (entry?.name || '经营工作台') + ' · 澄屿商业'
})
const app = createApp(App)
app.use(router)
app.config.errorHandler = error => {
  console.error(error)
  showError(error)
}
app.mount('#app')
