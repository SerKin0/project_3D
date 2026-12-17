import type {
  AdminStats,
  AdminUser,
  AuthConfig,
  DeclineReason,
  Material,
  MaterialsCatalog,
  Me,
  Modeler,
  ModelFile,
  OrderCreatePayload,
  OrderDetail,
  OrderDraft,
  OrderStatus,
  OrderSummary,
  Printer,
  PrinterInput,
  PrinterMaterialInput,
  PrinterMaterialItem,
  Quote,
  Role,
  Spool,
  SpoolInput,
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

const CSRF_COOKIE = 'print3d_csrf'
const CSRF_HEADER = 'X-CSRF-Token'
const SAFE_METHODS = new Set(['GET', 'HEAD', 'OPTIONS'])

function readCookie(name: string): string | null {
  if (typeof document === 'undefined') return null
  const prefix = `${name}=`
  for (const part of document.cookie.split(';')) {
    const trimmed = part.trim()
    if (trimmed.startsWith(prefix)) {
      const raw = trimmed.slice(prefix.length)
      try {
        return decodeURIComponent(raw)
      } catch {
        return raw
      }
    }
  }
  return null
}

async function ensureCsrfToken(): Promise<string | null> {
  const existing = readCookie(CSRF_COOKIE)
  if (existing) return existing
  // CSRF-cookie выставляет любой GET-ответ API; просим конфиг, если его ещё нет.
  try {
    await fetch(`${API_BASE}/auth/config`, { credentials: 'include', cache: 'no-store' })
  } catch {
    // Ниже вернём null — запрос уйдёт без заголовка и сервер его отклонит.
  }
  return readCookie(CSRF_COOKIE)
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const method = (options.method ?? 'GET').toUpperCase()
  const headers = new Headers(options.headers)
  if (options.body && !(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  if (!SAFE_METHODS.has(method)) {
    const token = await ensureCsrfToken()
    if (token) headers.set(CSRF_HEADER, token)
  }

  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...options,
      method,
      headers,
      credentials: 'include',
      cache: 'no-store',
    })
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
  login: (email: string, password: string) =>
    api<Me>('/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) }),
  register: (email: string, password: string, full_name: string) =>
    api<Me>('/auth/register', {
      method: 'POST',
      body: JSON.stringify({ email, password, full_name }),
    }),
  changePassword: (current_password: string, new_password: string) =>
    api<{ ok: boolean }>('/auth/password', {
      method: 'POST',
      body: JSON.stringify({ current_password, new_password }),
    }),
  logout: () => api<{ ok: boolean }>('/auth/logout', { method: 'POST' }),
  googleStartUrl: () => `${API_BASE}/auth/google/start`,
  telegram: (payload: Record<string, unknown>) =>
    api<Me>('/auth/telegram', { method: 'POST', body: JSON.stringify(payload) }),
}

export const usersApi = {
  updateProfile: (payload: {
    full_name: string
    contact_email?: string | null
    contact_telegram?: string | null
    modeler_bio?: string | null
    modeler_specialties?: string[] | null
    portfolio_url?: string | null
    roles?: Role[]
  }) => api<Me>('/users/me', { method: 'PATCH', body: JSON.stringify(payload) }),
}

export const modelersApi = {
  list: () => api<Modeler[]>('/modelers'),
}

export const materialsApi = {
  get: () => api<MaterialsCatalog>('/materials'),
  update: (code: string, patch: Partial<Material>) =>
    api<Material>(`/admin/materials/${code}`, { method: 'PATCH', body: JSON.stringify(patch) }),
  adjustStock: (code: string, delta_g: number) =>
    api<Material>(`/admin/materials/${code}/stock`, {
      method: 'POST',
      body: JSON.stringify({ delta_g }),
    }),
}

export const printerMaterialsApi = {
  list: () => api<{ items: PrinterMaterialItem[] }>('/workshop/materials'),
  add: (payload: PrinterMaterialInput) =>
    api<PrinterMaterialItem>('/workshop/materials', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  remove: (id: number) => api<void>(`/workshop/materials/${id}`, { method: 'DELETE' }),
}

export const filesApi = {
  staged: () => api<ModelFile[]>('/files/staged'),
  remove: (id: number) => api<void>(`/files/${id}`, { method: 'DELETE' }),
  duplicate: (id: number) =>
    api<ModelFile>(`/files/${id}/duplicate`, { method: 'POST' }),
  contentUrl: (id: number) => `${API_BASE}/files/${id}/content`,
  previewUrl: (id: number) => `${API_BASE}/files/${id}/preview`,
  uploadPreview: (id: number, png: Blob) =>
    api<ModelFile>(`/files/${id}/preview`, {
      method: 'POST',
      headers: { 'Content-Type': 'image/png' },
      body: png,
    }),
  upload: async (file: File, onProgress?: (percent: number) => void) => {
    const csrfToken = await ensureCsrfToken()
    return new Promise<ModelFile>((resolve, reject) => {
      const xhr = new XMLHttpRequest()
      xhr.open('POST', `${API_BASE}/files`)
      xhr.withCredentials = true
      if (csrfToken) xhr.setRequestHeader(CSRF_HEADER, csrfToken)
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
    })
  },
}

export const ordersApi = {
  quote: (draft: OrderDraft) =>
    api<Quote>('/orders/quote', { method: 'POST', body: JSON.stringify(draft) }),
  create: (payload: OrderCreatePayload) =>
    api<OrderDetail>('/orders', { method: 'POST', body: JSON.stringify(payload) }),
  list: (scope: 'mine' | 'all' | 'queue' = 'mine', status?: OrderStatus) => {
    const params = new URLSearchParams({ scope })
    if (status) params.set('status', status)
    return api<OrderSummary[]>(`/orders?${params.toString()}`)
  },
  get: (id: number) => api<OrderDetail>(`/orders/${id}`),
  cancel: (id: number) => api<OrderDetail>(`/orders/${id}/cancel`, { method: 'POST' }),
  archiveUrl: (id: number) => `${API_BASE}/orders/${id}/archive`,
}

export const printersApi = {
  list: (admin = false) => api<Printer[]>(`/printers${admin ? '?admin=true' : ''}`),
  mine: () => api<Printer[]>('/printers/mine'),
  createMine: (payload: PrinterInput) =>
    api<Printer>('/printers/mine', { method: 'POST', body: JSON.stringify(payload) }),
  updateMine: (id: number, payload: Partial<PrinterInput>) =>
    api<Printer>(`/printers/mine/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  deleteMine: (id: number) => api<void>(`/printers/mine/${id}`, { method: 'DELETE' }),
}

export const spoolsApi = {
  mine: () => api<Spool[]>('/spools'),
  create: (payload: SpoolInput) =>
    api<Spool>('/spools', { method: 'POST', body: JSON.stringify(payload) }),
  cancel: (id: number) => api<Spool>(`/spools/${id}`, { method: 'DELETE' }),
}

export const workshopApi = {
  orders: (status = 'queue', q = '') => {
    const params = new URLSearchParams({ status })
    if (q.trim()) params.set('q', q.trim())
    return api<OrderSummary[]>(`/workshop/orders?${params.toString()}`)
  },
  declineReasons: () => api<DeclineReason[]>('/workshop/decline-reasons'),
  accept: (id: number, printer_id: number, comment = '') =>
    api<OrderDetail>(`/workshop/orders/${id}/accept`, {
      method: 'POST',
      body: JSON.stringify({ printer_id, comment }),
    }),
  start: (id: number) =>
    api<OrderDetail>(`/workshop/orders/${id}/start`, { method: 'POST' }),
  finish: (id: number, comment = '') =>
    api<OrderDetail>(`/workshop/orders/${id}/finish`, {
      method: 'POST',
      body: JSON.stringify({ comment }),
    }),
  decline: (id: number, reason: string, comment = '') =>
    api<OrderDetail>(`/workshop/orders/${id}/decline`, {
      method: 'POST',
      body: JSON.stringify({ reason, comment }),
    }),
  comment: (id: number, text: string) =>
    api<OrderDetail>(`/workshop/orders/${id}/comment`, {
      method: 'POST',
      body: JSON.stringify({ text }),
    }),
  spools: (status = 'offered') =>
    api<Spool[]>(`/workshop/spools?status=${encodeURIComponent(status)}`),
  acceptSpool: (id: number) =>
    api<Spool>(`/workshop/spools/${id}/accept`, { method: 'POST' }),
  declineSpool: (id: number, reason: string) =>
    api<Spool>(`/workshop/spools/${id}/decline`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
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
      price_rub: number
    }>,
  ) => api<OrderDetail>(`/admin/orders/${id}`, { method: 'PATCH', body: JSON.stringify(patch) }),
  users: (q = '') => api<{ items: AdminUser[] }>(`/admin/users?q=${encodeURIComponent(q)}`),
  updateUser: (
    id: number,
    patch: { roles?: Role[]; requested_roles?: Role[]; is_active?: boolean },
  ) => api<AdminUser>(`/admin/users/${id}`, { method: 'PATCH', body: JSON.stringify(patch) }),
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
