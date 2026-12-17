export type Role = 'guest' | 'student' | 'staff' | 'modeler' | 'printer' | 'admin'
export type OrderStatus = 'new' | 'accepted' | 'printing' | 'done' | 'rejected' | 'cancelled'
export type Billing = 'spool' | 'manual'
export type SpoolMode = 'exchange' | 'print'
export type SpoolStatus = 'offered' | 'accepted' | 'declined' | 'cancelled'

export interface User {
  id: number
  email: string | null
  full_name: string
  avatar_url: string | null
  role: Role
  roles: Role[]
  requested_roles: Role[]
  telegram_username: string | null
  contact_email: string | null
  contact_telegram: string | null
  modeler_bio: string
  modeler_specialties: string[]
  portfolio_url: string | null
  has_password: boolean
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
  stats: UserStats
}

export interface FileColor {
  hex: string
  name: string
  share: number
  triangles: number
  area_mm2: number
  volume_mm3: number | null
}

export interface FilePart {
  id: string
  name: string
  plate: number | null
  volume_mm3: number
  bbox: number[] | null
  triangles: number
  index: number
  color: string | null
}

export interface ModelFile {
  id: number
  orig_filename: string
  ext: string
  size_bytes: number
  quantity: number
  material: string | null
  color: string | null
  quality: string
  infill_pct: number
  postprocessing: string[]
  plates: number
  volume_mm3: number | null
  surface_mm2: number | null
  bbox: number[] | null
  triangles: number | null
  watertight: boolean | null
  parse_error: string | null
  has_preview: boolean
  colors: FileColor[]
  multicolor: boolean
  parts: FilePart[]
  created_at: string
}

export interface FileMaterialInput {
  file_id: number
  material: string
  color: string
}

export interface FilePartInput {
  file_id: number
  part_id: string
  material: string
  color: string
  quantity: number
  enabled?: boolean
}

export interface FileSettingsInput {
  file_id: number
  quality: string
  infill_pct: number
  postprocessing: string[]
}

export interface ColorMapping {
  file_id: number
  hex: string
  color: string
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
  machine_hour_rub: number
  min_price_rub: number
}

export interface BreakdownItem {
  label: string
  rub: number
}

export interface PrinterFit {
  id: number
  fits: boolean
  material_ok: boolean
  reasons: string[]
}

export interface FileQuote {
  file_id: number
  name: string
  material: string
  color: string
  quality: string
  infill_pct: number
  postprocessing: string[]
  quantity: number
  weight_g: number | null
  price_rub: number
}

export interface Quote {
  weight_g: number | null
  price_rub: number
  material_rub: number
  machine_rub: number
  postprocessing_rub: number
  print_minutes: number | null
  billing: Billing
  own_material: boolean
  spool_id: number | null
  warnings: string[]
  breakdown: BreakdownItem[]
  printer_fits: PrinterFit[]
  files_count: number
  can_place: boolean
  color_map: ColorMapping[]
  multicolor: boolean
  part_map: FilePartInput[]
  file_costs: FileQuote[]
  file_settings: FileSettingsInput[]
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
  color_map?: ColorMapping[]
  file_materials?: FileMaterialInput[]
  file_settings?: FileSettingsInput[]
  file_parts?: FilePartInput[]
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
  weight_g: number | null
  price_rub: number
  print_minutes: number | null
  deadline: string | null
  spool_id: number | null
  decline_reason: string
  color_map: ColorMapping[]
  multicolor: boolean
  part_map: FilePartInput[]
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
  owner_id: number | null
  owner_name: string
  manufacturer: string
  technology: string
  multicolor: boolean
  multicolor_system: string
  color_count: number
  tool_changer: boolean
  nozzle_count: number
  build_x: number
  build_y: number
  build_z: number
  max_nozzle_temp_c: number | null
  enclosed: boolean
  chamber_heater: boolean
  materials: string[]
  power_w: number
  electricity_price_per_kwh: number
  depreciation_per_hour: number
  maintenance_per_hour: number
  other_per_hour: number
  hour_cost_rub: number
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
  mode: SpoolMode
  status: SpoolStatus
  payout_rub: number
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
  registration_enabled: boolean
  password_min_length: number
  google_enabled: boolean
  telegram_bot_username: string | null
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
  recent: OrderSummary[]
}

export interface AdminUser {
  user: User
  orders_count: number
}

export interface PrinterInput {
  name: string
  owner_id?: number | null
  manufacturer: string
  technology: string
  multicolor: boolean
  multicolor_system: string
  color_count: number
  tool_changer: boolean
  nozzle_count: number
  build_x: number
  build_y: number
  build_z: number
  max_nozzle_temp_c: number | null
  enclosed: boolean
  chamber_heater: boolean
  power_w: number
  electricity_price_per_kwh: number
  depreciation_per_hour: number
  maintenance_per_hour: number
  other_per_hour: number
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
