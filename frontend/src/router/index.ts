import { createRouter, createWebHistory } from 'vue-router'
import SessionListView from '../views/SessionListView.vue'
import DeviceDashboard from '../views/DeviceDashboard.vue'
import AuditTaskList from '../views/AuditTaskList.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: '/sessions' },
    { path: '/sessions', component: SessionListView },
    { path: '/devices', component: DeviceDashboard },
    { path: '/audit-tasks', component: AuditTaskList },
  ],
})

export default router
