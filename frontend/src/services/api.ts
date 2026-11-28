import axios from 'axios'
// In development, Vite proxies /api to FastAPI. This keeps phone and HTTPS
// tunnel requests same-origin; production can set an explicit API URL.
const configuredUrl = import.meta.env.VITE_API_URL as string | undefined
const baseURL = configuredUrl && !/(localhost|127\.0\.0\.1)/i.test(configuredUrl)
  ? configuredUrl
  : '/api'
export const api = axios.create({ baseURL })
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})
