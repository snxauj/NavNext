import { createRouter, createWebHistory } from 'vue-router'
import AdminLayout from '@/views/admin/AdminLayout.vue'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/', name: 'home', component: () => import('@/views/HomeView.vue') },
    {
      path: '/admin',
      component: AdminLayout,
      redirect: '/admin/login',
      children: [
        { path: 'login', name: 'admin-login', component: () => import('@/views/admin/LoginView.vue') },
        { path: 'dashboard', name: 'admin-dashboard', meta: { title: '仪表盘' }, component: () => import('@/views/admin/DashboardView.vue') },
        { path: 'bookmarks', name: 'admin-bookmarks', meta: { title: '书签管理' }, component: () => import('@/views/admin/BookmarksView.vue') },
        // 分类管理已并入「书签管理」的树形视图；旧链接重定向过去，避免 404。
        { path: 'categories', redirect: '/admin/bookmarks' },
        { path: 'tags', name: 'admin-tags', meta: { title: '标签管理' }, component: () => import('@/views/admin/TagsView.vue') },
        { path: 'settings', name: 'admin-settings', meta: { title: '系统设置' }, component: () => import('@/views/admin/SettingsView.vue') },
      ],
    },
  ],
})

export default router
