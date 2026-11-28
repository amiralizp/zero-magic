import { client } from '@/client/client.gen'
import { getAuthToken } from './authToken'

client.setConfig({
  baseUrl: '',
})

client.interceptors.request.use((request) => {
  const token = getAuthToken()
  if (token) {
    request.headers.set('Authorization', `Bearer ${token}`)
  }
  return request
})

export { client }
