import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import PipelineView from '@/views/PipelineView.vue'
import ReliefView from '@/views/ReliefView.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/pipeline', name: 'pipeline', component: PipelineView },
    { path: '/red_tide_relief', name: 'red_tide_relief', component: ReliefView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
