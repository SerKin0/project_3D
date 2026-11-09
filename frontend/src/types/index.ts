export type Role = 'student' | 'staff' | 'admin'
export type OrderStatus = 'new' | 'accepted' | 'printing' | 'done' | 'rejected' | 'cancelled'
export type Billing = 'quota' | 'credits' | 'manual'

export interface User {
  id: number
  email: string | null
  full_name: string
  avatar_url: string | null
  role: Role
  is_active: boolean
  created_at: string
}

export interface UserShort {
  id: number
  full_name: string
  email: string | null
  avatar_url: string | null
  role: Role
}

export interface Quota {
  total: number
  used: number
  remaining: number
  resets_at: string
}

export interface UserStats {
  orders_total: number
  orders_active: number
}

export interface Me {
  user: User
  balance_credits: number
  quota: Quota | null
  stats: UserStats
}

export interface ModelFile {
  id: number
  orig_filename: string
  ext: string
  size_bytes: number
  volume_mm3: number | null
  surface_mm2: number | null
  bbox: number[] | null
  triangles: number | null
  watertight: boolean | null
  parse_error: string | null
  created_at: string
}

export interface Material {
  code: string
  label: string
  density: number
  price_per_g: number
  quota: boolean
  throughput_g_h: number
  description: string
}

export interface ColorOption {
  code: string
  label: string
  hex: string
}

export interface Quality {
  code: string
  label: string
  layer_mm: number
  price_mult: number
  time_mult: number
  description: string
}

export interface PostprocessingOption {
  code: string
  label: string
  price: number
  description: string
}

export interface MaterialsCatalog {
  materials: Material[]
  colors: ColorOption[]
  qualities: Quality[]
  postprocessing: PostprocessingOption[]
  quota_materials: string[]
  staff_monthly_quota_g: number
  shell_fraction: number
}

export interface BreakdownItem {
  label: string
  credits: number
}

export interface Quote {
  weight_g: number | null
  price_credits: number
  print_minutes: number | null
  billing: Billing
  amount_due_credits: number
  balance_credits: number
  quota: Quota | null
  warnings: string[]
  breakdown: BreakdownItem[]
  files_count: number
  can_place: boolean
}

export interface OrderDraft {
  file_ids: number[]
  material: string
  color: string
  quality: string
  infill_pct: number
  quantity: number
  postprocessing: string[]
  printer_id: number | null
}

export interface OrderCreatePayload extends OrderDraft {
  title: string
  comment: string
  deadline: string | null
  quick?: boolean
}

export interface OrderSummary {
  id: number
  number: string
  title: string
  status: OrderStatus
  material: string
  color: string
  quality: string
  infill_pct: number
  quantity: number
  postprocessing: string[]
  billing: Billing
  charged: boolean
  weight_g: number | null
  price_credits: number
  print_minutes: number | null
  deadline: string | null
  created_at: string
  updated_at: string
  user: UserShort
  files: ModelFile[]
}

export interface OrderEvent {
  id: number
  status: OrderStatus
  note: string
  created_at: string
  author: UserShort | null
}

export interface Printer {
  id: number
  name: string
  owner_name: string
  build_x: number
  build_y: number
  build_z: number
  materials: string[]
  hours_per_day: number
  is_active: boolean
  notes: string
}

export interface OrderDetail extends OrderSummary {
  comment: string
  admin_note: string
  printer: Printer | null
  events: OrderEvent[]
}

export interface CatalogFile {
  name: string
  url: string
  ext: string
}

export interface CatalogExtract {
  site: string
  url: string
  title: string
  description: string
  image: string
  files: CatalogFile[]
  note: string
}

export interface SuggestedFields {
  title?: string
  comment?: string
  material?: string
  color?: string
  quality?: string
  infill_pct?: number
  quantity?: number
  postprocessing?: string[]
  deadline?: string
}

export interface SuggestResult {
  source: 'llm' | 'heuristic' | string
  fields: SuggestedFields
  notes: string[]
}

export interface AuthConfig {
  app_name: string
  demo_mode: boolean
  google_enabled: boolean
  telegram_bot_username: string | null
  assistant_enabled: boolean
  welcome_credits: number
  staff_monthly_quota_g: number
  public_url: string
}

export interface AdminStats {
  total: number
  new: number
  in_progress: number
  done: number
  rejected: number
  users: number
  done_grams_month: number
  credits_balance_total: number
  recent: OrderSummary[]
}

export interface AdminUser {
  user: User
  balance_credits: number
  orders_count: number
  quota: Quota | null
}

export interface Transaction {
  id: number
  delta: number
  reason: string
  order_id: number | null
  created_at: string
}

export interface PrinterInput {
  name: string
  owner_name: string
  build_x: number
  build_y: number
  build_z: number
  materials: string[]
  hours_per_day: number
  is_active: boolean
  notes: string
}
