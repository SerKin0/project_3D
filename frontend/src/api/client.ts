import type {
  AdminStats,
  AdminUser,
  AuthConfig,
  CatalogExtract,
  Me,
  MaterialsCatalog,
  ModelFile,
  OrderCreatePayload,
  OrderDetail,
  OrderDraft,
  OrderStatus,
  OrderSummary,
  Printer,
  PrinterInput,
  Quote,
  Role,
  SuggestResult,
  Transaction,
} from '../types'

export const API_BASE = import.meta.env.VITE_API_BASE ?? '/api'

export class ApiError extends Error {
  status: number
  detail: string

  constructor(status: number, detail: string) {
    super(detail)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }
}

function extractDetail(payload: unknown): string {
  if (typeof payload === 'string') return payload
  if (payload && typeof payload === 'object') {
    const detail = (payload as { detail?: unknown }).detail
    if (typeof detail === 'string') return detail
    if (Array.isArray(detail)) {
      return detail
        .map((item) => {
          if (item && typeof item === 'object' && 'msg' in item) return String((item as { msg: unknown }).msg)
          return String(item)
        })
        .join('; ')
    }
  }
  return 'Не удалось выполнить запрос'
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers)
  if (options.body && !(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, { ...options, headers, credentials: 'include' })
  } catch {
    throw new ApiError(0, 'Сервер недоступен. Проверьте подключение.')
  }

  if (response.status === 204) return undefined as T
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    throw new ApiError(response.status, extractDetail(data))
  }
  return data as T
}

export const authApi = {
  config: () => api<AuthConfig>('/auth/config'),
  me: () => api<Me>('/auth/me'),
  demo: (role: Role) =>
    api<Me>('/auth/demo', { method: 'POST', body: JSON.stringify({ role }) }),
  logout: () => api<{ ok: boolean }>('/auth/logout', { method: 'POST' }),
  googleStartUrl: () => `${API_BASE}/auth/google/start`,
  telegram: (payload: Record<string, unknown>) =>
    api<Me>('/auth/telegram', { method: 'POST', body: JSON.stringify(payload) }),
}

export const usersApi = {
  updateProfile: (full_name: string) =>
    api<Me>('/users/me', { method: 'PATCH', body: JSON.stringify({ full_name }) }),
  transactions: () => api<Transaction[]>('/users/me/transactions'),
}

export const materialsApi = {
  get: () => api<MaterialsCatalog>('/materials'),
}

export const filesApi = {
  staged: () => api<ModelFile[]>('/files/staged'),
  remove: (id: number) => api<void>(`/files/${id}`, { method: 'DELETE' }),
  contentUrl: (id: number) => `${API_BASE}/files/${id}/content`,
  upload: (file: File, onProgress?: (percent: number) => void) =>
    new Promise<ModelFile>((resolve, reject) => {
      const xhr = new XMLHttpRequest()
      xhr.open('POST', `${API_BASE}/files`)
      xhr.withCredentials = true
      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable && onProgress) {
          onProgress(Math.round((event.loaded / event.total) * 100))
        }
      }
      xhr.onerror = () => reject(new ApiError(0, 'Не удалось загрузить файл'))
      xhr.onload = () => {
        let payload: unknown = null
        try {
          payload = JSON.parse(xhr.responseText)
        } catch {
          payload = null
        }
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(payload as ModelFile)
        } else {
          reject(new ApiError(xhr.status, extractDetail(payload)))
        }
      }
      const form = new FormData()
      form.append('file', file, file.name)
      xhr.send(form)
    }),
}

export const ordersApi = {
  quote: (draft: OrderDraft) =>
    api<Quote>('/orders/quote', { method: 'POST', body: JSON.stringify(draft) }),
  create: (payload: OrderCreatePayload) =>
    api<OrderDetail>('/orders', { method: 'POST', body: JSON.stringify(payload) }),
  list: (scope: 'mine' | 'all' = 'mine', status?: OrderStatus) => {
    const params = new URLSearchParams({ scope })
    if (status) params.set('status', status)
    return api<OrderSummary[]>(`/orders?${params.toString()}`)
  },
  get: (id: number) => api<OrderDetail>(`/orders/${id}`),
  cancel: (id: number) => api<OrderDetail>(`/orders/${id}/cancel`, { method: 'POST' }),
}

export const printersApi = {
  list: (admin = false) => api<Printer[]>(`/printers${admin ? '?admin=true' : ''}`),
}

export const catalogApi = {
  extract: (url: string) =>
    api<CatalogExtract>('/catalog/extract', { method: 'POST', body: JSON.stringify({ url }) }),
  importFile: (payload: { url: string; file_url?: string; filename?: string }) =>
    api<ModelFile>('/catalog/import', { method: 'POST', body: JSON.stringify(payload) }),
}

export const assistantApi = {
  suggest: (message: string, files: string[] = []) =>
    api<SuggestResult>('/assistant/suggest', {
      method: 'POST',
      body: JSON.stringify({ message, files }),
    }),
}

export const adminApi = {
  stats: () => api<AdminStats>('/admin/stats'),
  orders: (status?: OrderStatus) =>
    api<OrderSummary[]>(`/admin/orders${status ? `?status=${status}` : ''}`),
  updateOrder: (
    id: number,
    patch: Partial<{
      status: OrderStatus
      admin_note: string
      printer_id: number | null
      price_credits: number
    }>,
  ) => api<OrderDetail>(`/admin/orders/${id}`, { method: 'PATCH', body: JSON.stringify(patch) }),
  users: (q = '') => api<{ items: AdminUser[] }>(`/admin/users?q=${encodeURIComponent(q)}`),
  updateUser: (id: number, patch: { role?: Role; is_active?: boolean }) =>
    api<AdminUser>(`/admin/users/${id}`, { method: 'PATCH', body: JSON.stringify(patch) }),
  grantCredits: (id: number, delta: number, reason: string) =>
    api<{ user_id: number; balance_credits: number }>(`/admin/users/${id}/credits`, {
      method: 'POST',
      body: JSON.stringify({ delta, reason }),
    }),
  adjustQuota: (id: number, delta_g: number, reason: string) =>
    api<{ user_id: number; remaining: number | null }>(`/admin/users/${id}/quota`, {
      method: 'POST',
      body: JSON.stringify({ delta_g, reason }),
    }),
  createPrinter: (payload: PrinterInput) =>
    api<Printer>('/admin/printers', { method: 'POST', body: JSON.stringify(payload) }),
  updatePrinter: (id: number, payload: Partial<PrinterInput>) =>
    api<Printer>(`/admin/printers/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  deletePrinter: (id: number) => api<void>(`/admin/printers/${id}`, { method: 'DELETE' }),
}

export function formatApiError(error: unknown): string {
  if (error instanceof ApiError) return error.detail
  if (error instanceof Error) return error.message
  return 'Неизвестная ошибка'
}
