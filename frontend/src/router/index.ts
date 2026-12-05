import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/login',
      name: 'login',
      component: () => import('@/views/LoginView.vue'),
      meta: { public: true },
    },
    {
      path: '/invite/:token',
      name: 'accept-invite',
      component: () => import('@/views/AcceptInviteView.vue'),
      meta: { public: true },
    },
    {
      path: '/',
      name: 'board',
      component: () => import('@/views/BoardView.vue'),
    },
    {
      path: '/cards/:id',
      name: 'card',
      component: () => import('@/views/BoardView.vue'),
      props: true,
    },
    {
      path: '/prds',
      name: 'prds',
      component: () => import('@/views/BoardView.vue'),
    },
    {
      path: '/rules',
      name: 'rules',
      component: () => import('@/views/BoardView.vue'),
    },
    {
      path: '/:pathMatch(.*)*',
      redirect: '/',
    },
  ],
})

router.beforeEach((to) => {
  const auth = useAuthStore()
  if (!to.meta.public && !auth.isAuthenticated) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  if (to.name === 'login' && auth.isAuthenticated) {
    return { name: 'board' }
  }
})

export default router
