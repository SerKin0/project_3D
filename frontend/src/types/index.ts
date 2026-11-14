export type Role = 'student' | 'staff' | 'modeler' | 'printer' | 'admin'
export type OrderStatus = 'new' | 'accepted' | 'printing' | 'done' | 'rejected' | 'cancelled'
export type Billing = 'credits' | 'spool' | 'manual'
export type SpoolMode = 'credits' | 'print'
export type SpoolStatus = 'offered' | 'accepted' | 'declined' | 'cancelled'

export interface User {
  id: number
  email: string | null
  full_name: string
  avatar_url: string | null
  role: Role
  roles: Role[]
  telegram_username: string | null
  contact_email: string | null
  contact_telegram: string | null
  modeler_bio: string
  modeler_specialties: string[]
  portfolio_url: string | null
  is_active: boolean
  created_at: string
}

export interface UserShort {
  id: number
  full_name: string
  email: string | null
  avatar_url: string | null
  role: Role
  roles: Role[]
}

export interface UserStats {
  orders_total: number
  orders_active: number
}

export interface Me {
  user: User
  balance_credits: number
  balance_rub: number
  credit_rub_rate: number
  stats: UserStats
}

export interface ModelFile {
  id: number
  orig_filename: string
  ext: string
  size_bytes: number
  quantity: number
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
  group: string
  group_label: string
  grade: string
  density: number
  price_per_kg_rub: number
  throughput_g_h: number
  description: string
  vendor: string
  stock_g: number
  in_stock: boolean
  stock_status: 'in_stock' | 'low' | 'out'
  nozzle_temp_c: number | null
  bed_temp_c: number | null
  chamber_required: boolean
  drying: string
  notes: string
  speed_range: string
  shrinkage: string
  strength_pct: number
}

export interface ColorOption {
  code: string
  label: string
  hex: string
}

export interface PaletteColor extends ColorOption {
  printers: number
}

export interface PrinterMaterialItem {
  id: number
  material: string
  material_label: string
  color_code: string
  color_label: string
  color_hex: string
  created_at: string
  updated_at: string
}

export interface PrinterMaterialInput {
  material: string
  color_code: string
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
  price_rub: number
  description: string
}

export interface MaterialsCatalog {
  materials: Material[]
  colors: ColorOption[]
  palettes: Record<string, PaletteColor[]>
  qualities: Quality[]
  postprocessing: PostprocessingOption[]
  credit_rub_rate: number
  machine_hour_rub: number
  min_price_rub: number
}

export interface BreakdownItem {
  label: string
  rub: number
  credits: number
}

export interface PrinterFit {
  id: number
  fits: boolean
  material_ok: boolean
  reasons: string[]
}

export interface Quote {
  weight_g: number | null
  price_credits: number
  price_rub: number
  material_rub: number
  machine_rub: number
  postprocessing_rub: number
  credit_rub_rate: number
  print_minutes: number | null
  billing: Billing
  amount_due_credits: number
  amount_due_rub: number
  balance_credits: number
  balance_rub: number
  own_material: boolean
  spool_id: number | null
  warnings: string[]
  breakdown: BreakdownItem[]
  printer_fits: PrinterFit[]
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
  quantities?: number[]
  postprocessing: string[]
  printer_id: number | null
  spool_id: number | null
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
  price_rub: number
  print_minutes: number | null
  deadline: string | null
  spool_id: number | null
  decline_reason: string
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

export interface Spool {
  id: number
  user: UserShort
  material: string
  weight_g: number
  remaining_g: number
  price_per_kg_rub: number
  value_rub: number
  value_credits: number
  mode: SpoolMode
  status: SpoolStatus
  credits_issued: number
  note: string
  created_at: string
  accepted_at: string | null
}

export interface OrderDetail extends OrderSummary {
  comment: string
  admin_note: string
  printer: Printer | null
  spool: Spool | null
  events: OrderEvent[]
}

export interface Modeler {
  id: number
  full_name: string
  avatar_url: string | null
  telegram: string | null
  email: string | null
  bio: string
  specialties: string[]
  portfolio_url: string | null
}

export interface AuthConfig {
  app_name: string
  demo_mode: boolean
  google_enabled: boolean
  telegram_bot_username: string | null
  welcome_credits: number
  staff_welcome_credits: number
  credit_rub_rate: number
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

export interface DeclineReason {
  code: string
  label: string
}

export interface SpoolInput {
  material: string
  weight_g: number
  price_per_kg_rub?: number
  mode: SpoolMode
  note: string
}
