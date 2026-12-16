import axios from 'axios'
import type { AxiosInstance, AxiosRequestConfig } from 'axios'

declare module 'axios' {
  interface AxiosRequestConfig {
    /** 404 属于正常结果（如扫码查不到商品），由调用方处理，不弹全局错误提示 */
    ignoreNotFound?: boolean
  }
}

let messageApi: {
  success: (msg: string) => void
  error: (msg: string) => void
  info: (msg: string) => void
  warning: (msg: string) => void
} | null = null

export const setMessageApi = (api: typeof messageApi) => {
  messageApi = api
}

const instance: AxiosInstance = axios.create({
  baseURL: '/api/v1',
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
})

// 请求拦截器
instance.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('token')
    if (token) {
      config.headers.Authorization = `Bearer ${token}`
    }
    return config
  },
  (error) => {
    return Promise.reject(error)
  }
)

/** 下载类请求的响应是 Blob，出错时要读出里面的 JSON 才能拿到错误原因 */
const readErrorBody = async (data: unknown) => {
  if (!(data instanceof Blob)) return data as { detail?: unknown; message?: string } | undefined
  try {
    return JSON.parse(await data.text())
  } catch {
    return undefined
  }
}

// 响应拦截器
instance.interceptors.response.use(
  (response) => {
    return response.data
  },
  async (error) => {
    if (error.response) {
      const { status } = error.response
      const data = await readErrorBody(error.response.data)
      const errorMsg = data?.detail || data?.message || '请求失败'

      if (status === 401) {
        if (error.config?.url?.includes('/auth/login')) {
          messageApi?.error(errorMsg || '用户名或密码错误')
        } else {
          localStorage.removeItem('token')
          window.location.href = '/login'
        }
      } else if (status === 403) {
        messageApi?.error('没有权限访问')
      } else if (status === 404) {
        if (!error.config?.ignoreNotFound) messageApi?.error('请求的资源不存在')
      } else if (status === 422) {
        const validationErrors = data?.detail
        if (Array.isArray(validationErrors)) {
          const msg = validationErrors.map(e => e.msg).join(', ')
          messageApi?.error(msg || '参数错误')
        } else {
          messageApi?.error(errorMsg)
        }
      } else if (status === 500) {
        messageApi?.error(`服务器错误: ${errorMsg}`)
      } else if (status === 400) {
        messageApi?.error(errorMsg)
      } else {
        messageApi?.error(errorMsg)
      }
    } else if (error.request) {
      messageApi?.error('服务器无响应，请检查网络连接')
    } else {
      messageApi?.error(`请求失败: ${error.message}`)
    }
    return Promise.reject(error)
  }
)

// 封装请求方法
export const request = {
  get: <T = unknown>(url: string, config?: AxiosRequestConfig): Promise<T> =>
    instance.get<T>(url, config) as Promise<T>,

  post: <T = unknown>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T> =>
    instance.post<T>(url, data, config) as Promise<T>,

  put: <T = unknown>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T> =>
    instance.put<T>(url, data, config) as Promise<T>,

  delete: <T = unknown>(url: string, config?: AxiosRequestConfig): Promise<T> =>
    instance.delete<T>(url, config) as Promise<T>,
}

/** 下载文件可能较慢，不限制时长；失败时与其它请求一样提示原因、登录过期时跳转登录页 */
export const DOWNLOAD_CONFIG: AxiosRequestConfig = { responseType: 'blob', timeout: 0 }

export default instance
