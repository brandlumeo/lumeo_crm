export interface CompanySummary {
  id: string;
  name: string;
  slug: string;
  status: string;
  currency: string;
  company_email?: string | null;
  company_website?: string | null;
  invoice_template?: string;
  invoice_logo?: string | null;
  invoice_terms?: string | null;
  invoice_other_information?: string | null;
  show_client_company_name?: boolean;
  show_client_email?: boolean;
  show_client_phone?: boolean;
  show_client_address?: boolean;
  show_tax_number_on_invoice?: boolean;
  show_project_on_invoice?: boolean;
  show_status_on_invoice?: boolean;
  show_authorised_signatory?: boolean;
  show_tax_calculation_message?: boolean;
  tax_id?: string | null;
  tax_id_label?: string | null;
  authorised_signatory?: string | null;
  authorised_signatory_signature?: string | null;
  show_client_name?: boolean;
  hsn_sac_code_show?: boolean;
  invoice_language?: string;
  email_letterhead_enabled?: boolean;
  email_letterhead_mode?: "structured" | "banner";
  email_letterhead_logo?: string | null;
  effective_letterhead_logo?: string | null;
  email_letterhead_accent_color?: string | null;
  email_letterhead_tagline?: string | null;
  email_letterhead_signature?: string | null;
  email_letterhead_footer?: string | null;
}

export interface CompanyDetail extends CompanySummary {
  lead_statuses?: string[];
  trial_ends_at: string | null;
  is_trial_active: boolean;
  created_at: string;
  currency: string;
  custom_links: { id: number; label: string; url: string; type: string }[];
  domain: string | null;
  address_line1: string | null;
  address_line2: string | null;
  city: string | null;
  state: string | null;
  postal_code: string | null;
  country: string | null;
  timezone: string;
  date_format: string;
  time_format: string;
  language: string;
  datatable_row_limit: number;
  employee_can_export_data: boolean;
  allow_client_signup: boolean;
  need_admin_approval_after_client_signup: boolean;
  stripe_public_key: string | null;
  stripe_secret_key: string | null;
  paypal_client_id: string | null;
  paypal_secret: string | null;
  razorpay_key_id: string | null;
  razorpay_key_secret: string | null;
  whatsapp_access_token: string | null;
  whatsapp_phone_number_id: string | null;
  whatsapp_business_account_id: string | null;
  meta_pixel_id?: string | null;
  meta_page_id?: string | null;
  meta_page_name?: string | null;
  meta_leadgen_subscribed?: boolean;
  invoice_prefix: string;
  quote_prefix: string;
  default_tax_rate: string;
  payment_terms: string;
  invoice_logo: string | null;
  authorised_signatory_signature: string | null;
  invoice_language: string;
  invoice_due_after_days: number;
  send_reminder_before_days: number;
  send_reminder_after_days: number;
  show_tax_number_on_invoice: boolean;
  hsn_sac_code_show: boolean;
  show_tax_calculation_message: boolean;
  show_status_on_invoice: boolean;
  show_authorised_signatory: boolean;
  show_client_name: boolean;
  show_client_company_name: boolean;
  show_client_email: boolean;
  show_client_phone: boolean;
  show_client_address: boolean;
  show_project_on_invoice: boolean;
  invoice_template: string;
  invoice_terms: string;
  invoice_other_information: string | null;
  contract_prefix: string;
  contract_number_separator: string;
  contract_number_digits: number;
  tax_id: string | null;
  tax_id_label: string | null;
  taxes: { id: string; name: string; rate: number; is_default: boolean }[];
  ticket_prefix: string;
  default_ticket_priority: string;
  allow_customer_portal_tickets: boolean;
  ticket_visibility_setting: string;
  ticket_agents: { id: string; name: string; group: string; status: string }[];
  ticket_groups: { id: string; name: string }[];
  ticket_types: { id: string; name: string }[];
  ticket_channels: { id: string; name: string }[];
  ticket_reply_templates: { id: string; name: string; body: string }[];
  ticket_round_robin: boolean;
  project_prefix: string;
  default_project_view: string;
  require_project_approval: boolean;
  project_send_reminder: boolean;
  project_statuses: { id: string; name: string; color: string; isDefault: boolean }[];
  project_categories: { id: string; name: string }[];
  office_start_time: string;
  office_end_time: string;
  auto_clock_out_time?: string | null;
  late_mark_after_minutes: number;
  half_day_start_time?: string;
  half_day_late_mark_after_minutes?: number;
  allow_shift_change_request: boolean;
  save_clock_in_location: boolean;
  allow_self_clock_in: boolean;
  auto_clock_in_first_sign_in: boolean;
  clock_in_location_radius_check: boolean;
  office_latitude?: number | null;
  office_longitude?: number | null;
  office_radius_meters?: number;
  allow_clock_in_outside_shift: boolean;
  clock_in_ip_address_check: boolean;
  send_monthly_attendance_report: boolean;
  email_report_role: string;
  week_starts_from: string;
  attendance_reminder_status: boolean;
  employee_shifts: any[];
  weekend_policy: Record<string, string[]>;
  shift_rotations: any[];
  automated_shifts: any[];
  default_leave_quota: number;
  allow_half_day_leaves: boolean;
  require_leave_approval: boolean;
  leave_count_from: string;
  reporting_manager_leave_approval_role: string;
  leave_types: any[];
  allow_employee_invite: boolean;
  default_new_user_role: string;
  roles: any[];
  lead_prefix: string;
  default_lead_status: string;
  lead_assignment_round_robin: boolean;
  lead_sources?: { id: string; name: string }[];
  lead_pipelines?: { id: string; name: string; color: string }[];
  deal_pipelines?: { id: string; name: string; color: string }[];
  deal_agents?: string[];
  deal_categories?: { id: string; name: string }[];
  lead_round_robin_agents?: string[];
  require_time_log_approval: boolean;
  allow_manual_time_entry: boolean;
  default_billable_rate: string | number;
  timelog_stop_timer_after_shift?: boolean;
  timelog_send_tracker_reminders?: boolean;
  timelog_send_daily_report?: boolean;
  timelog_report_roles?: string[];
  task_default_priority: string;
  task_require_due_date: boolean;
  task_allow_subtasks: boolean;
  task_auto_assign_creator: boolean;
  task_reminder_before_days?: number;
  task_reminder_on_due_day?: boolean;
  task_reminder_after_days?: number;
  task_default_status_filter?: string;
  task_board_default_length?: number;
  task_client_visible_fields?: Record<string, boolean>;
  module_crm_enabled: boolean;
  module_hr_enabled: boolean;
  module_finance_enabled: boolean;
  module_projects_enabled: boolean;
  module_attendance_enabled: boolean;
  module_tickets_enabled: boolean;
  module_events_enabled: boolean;
  module_notice_board_enabled: boolean;
}

export interface UserSummary {
  id: number;
  username: string;
  email?: string;
  first_name: string;
  last_name: string;
  role: string;
  avatar?: string | null;
}

export interface WorkspaceOption {
  id: string;
  name: string;
  slug: string;
  status: string;
  role: string;
  is_primary: boolean;
}

export interface UserProfile extends UserSummary {
  email: string;
  company: CompanySummary | null;
  workspaces?: WorkspaceOption[];
  avatar: string | null;
  designation?: string;
  department?: string;
  employee_id?: string;
  timezone: string;
  prefix: string | null;
  mobile: string | null;
  country: string | null;
  language: string | null;
  gender: string | null;
  receive_email_notifications: boolean;
  enable_google_calendar: boolean;
  notify_new_lead: boolean;
  notify_deal_stage: boolean;
  notify_task_deadline: boolean;
  notify_workspace_updates: boolean;
  email_notifications: Record<string, boolean>;
  slack_notifications: Record<string, boolean>;
  push_notifications: Record<string, boolean>;
  emergency_contacts: any[];
  can_manage_team: boolean;
  has_management_access: boolean;
  is_superuser: boolean;
  is_staff: boolean;
  two_factor_enabled: boolean;
  two_factor_method: "disabled" | "email" | "google_authenticator";
  two_factor_secret?: string;
  two_factor_code?: string;
}

export interface Lead {
  id: number;
  company: CompanySummary;
  name: string;
  email: string;
  mobile: string | null;
  source: string | null;
  status: string;
  quality?: "unreviewed" | "high_quality" | "low_quality";
  assigned_to: UserSummary | null;
  custom_data: Record<string, any>;
  categories?: ServiceCategory[];
  score?: number | null;
  score_rationale?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ServiceCategory {
  id: number;
  company_id: number;
  name: string;
  color?: string | null;
  created_at: string;
}

export interface ServiceCategoryInput {
  name: string;
  color?: string | null;
}

export interface Customer {
  id: number;
  company: CompanySummary;
  name: string;
  email: string;
  phone: string;
  currency?: string;
  tax_id?: string;
  custom_data: Record<string, any>;
  has_portal_access?: boolean;
  created_at: string;
  updated_at: string;
}

export interface Deal {
  id: number;
  company: CompanySummary;
  title: string;
  amount: string;
  stage: string;
  deal_category?: string | null;
  customer_name?: string;
  custom_data: Record<string, any>;
  expected_close_date?: string | null;
  created_at: string;
  updated_at: string;
  row_order?: number;
  assigned_to?: UserSummary | null;
}


export interface Task {
  id: number;
  company: CompanySummary;
  title: string;
  due_date: string;
  status: string;
  assigned_to: UserSummary | null;
  created_at: string;
  updated_at: string;
  row_order?: number;
}

export interface Note {
  id: number;
  company: CompanySummary;
  content: string;
  created_at: string;
  updated_at: string;
}

export interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface LoginPayload {
  username: string;
  password: string;
  rememberMe?: boolean;
}

export interface TokenPair {
  access: string;
  refresh: string;
}

export interface LeadInput {
  name: string;
  email: string;
  mobile?: string;
  source?: string;
  status?: string;
  quality?: "unreviewed" | "high_quality" | "low_quality";
  assigned_to_id?: number | null;
  category_ids?: number[];
  created_at?: string;
  custom_data?: Record<string, any>;
}

export interface CustomerInput {
  name: string;
  email: string;
  phone: string;
  currency?: string;
  tax_id?: string;
  custom_data?: Record<string, any>;
}

export interface DealInput {
  title: string;
  amount: string;
  stage?: string;
  deal_category?: string | null;
  expected_close_date?: string | null;
  custom_data?: Record<string, any>;
}

export interface TaskInput {
  title: string;
  due_date: string;
  status?: string;
  assigned_to_id?: number | null;
  lead_id?: number | null;
  customer_id?: number | null;
  row_order?: number;
}

export interface NoteInput {
  content: string;
}

export interface ListParams {
  page?: number;
  search?: string;
  ordering?: string;
  status?: string;
  stage?: string;
  vendor?: number;
  email?: string;
  assigned_to?: number;
  due_date_from?: string;
  due_date_to?: string;
  min_amount?: string;
  max_amount?: string;
  deal?: number;
  lead?: number;
  customer?: number;
  limit?: number;
  page_size?: number;
}

export interface PlanLimits {
  max_users: number;
  max_leads: number;
  max_deals: number;
  price_monthly: number;
  price_yearly: number;
  max_leads_monthly: number;
  max_deals_monthly: number;
  max_leads_yearly: number;
  max_deals_yearly: number;
}

export interface Subscription {
  id: number;
  plan: string;
  plan_display: string;
  is_active: boolean;
  is_expired: boolean;
  is_trial: boolean;
  days_remaining: number | null;
  expires_at: string | null;
  plan_limits: PlanLimits;
  created_at: string;
  updated_at: string;
}

export interface PlanDetail {
  key: string;
  name: string;
  price_monthly: number;
  price_yearly: number;
  max_users: number;
  max_leads: number;
  max_deals: number;
  max_leads_monthly: number;
  max_leads_yearly: number;
  max_deals_monthly: number;
  max_deals_yearly: number;
  is_current: boolean;
}

export interface Notification {
  id: number;
  notification_type: string;
  notification_type_display: string;
  title: string;
  body: string;
  is_read: boolean;
  created_at: string;
}

export interface UnreadCount {
  count: number;
}

export interface TeamInvitation {
  id: number;
  email: string;
  first_name?: string;
  last_name?: string;
  designation?: string;
  department?: string;
  employee_id?: string;
  personal_message?: string;
  role: string;
  is_accepted: boolean;
  created_at: string;
  expires_at: string;
  is_expired: boolean;
}

export interface TeamData {
  users: UserProfile[];
  invites: TeamInvitation[];
}

export interface SearchData {
  leads: Lead[];
  customers: Customer[];
  deals: Deal[];
  tasks: Task[];
  quotes: Quote[];
  invoices: Invoice[];
  products: Product[];
  tickets: Ticket[];
  orders: any[]; // Order is missing, or maybe exported
  events: any[]; // Event is missing or exported
}

export interface Activity {
  id: number;
  company: CompanySummary;
  lead: number | null;
  deal: number | null;
  customer: number | null;
  activity_type: "call" | "meeting" | "email" | "note" | "status_change";
  description: string;
  is_pinned?: boolean;
  created_by: UserSummary | null;
  created_at: string;
}

export interface ActivityInput {
  lead?: number;
  deal?: number;
  customer?: number;
  activity_type: string;
  description: string;
  is_pinned?: boolean;
}

export interface Attachment {
  id: number;
  company: CompanySummary;
  lead: number | null;
  deal: number | null;
  customer: number | null;
  file: string;
  file_url: string;
  file_name: string;
  file_size: number;
  content_type: string;
  uploaded_by: UserSummary | null;
  created_at: string;
}

export interface Product {
  id: number;
  company: CompanySummary;
  name: string;
  sku: string;
  description: string;
  price: string;
  tax_rate: string;
  hsn_sac_code?: string;
  unit?: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface ProductInput {
  name: string;
  sku?: string;
  description?: string;
  price: string;
  tax_rate?: string;
  hsn_sac_code?: string;
  unit?: string;
  is_active?: boolean;
}

export interface Unit {
  id: number;
  name: string;
  is_default: boolean;
}

export interface QuoteLineItem {
  id?: number;
  product?: number;
  parent?: number | null;
  item_number?: string;
  is_included?: boolean;
  name: string;
  description?: string;
  quantity: number;
  unit_price: string;
  tax_rate: string;
  hsn_sac_code?: string;
  unit?: string;
  subtotal?: string;
  tax_amount?: string;
  total?: string;
}

export interface Quote {
  id: number;
  company: CompanySummary;
  deal: number | null;
  deal_details?: {
    id: number;
    title: string;
  };
  customer?: number | null;
  customer_details?: {
    name: string;
    company: string | null;
    email: string | null;
    phone: string | null;
    address?: string | null;
    custom_data?: {
      address?: string | null;
      [key: string]: any;
    };
  };
  lead?: number | null;
  lead_details?: {
    id: number;
    name: string;
    email?: string;
    mobile?: string;
    company?: string;
  };
  client_name?: string;
  client_address?: string;
  client_phone?: string;
  duration?: string;
  overview?: string;
  payment_schedule?: { milestone: string; amount: number }[];
  timeline?: { phase: string; description: string }[];
  client_responsibilities?: string[];
  exclusions?: string[];
  terms_conditions?: string[];
  settings?: any;
  quote_number: string;
  title: string;
  content: string;
  currency?: string;
  status: "draft" | "sent" | "accepted" | "declined" | "expired";
  valid_until: string | null;
  subtotal: string;
  discount_type?: "flat" | "percent";
  discount_value?: string;
  discount_amount?: string;
  tax_amount: string;
  total: string;
  items: QuoteLineItem[];
  public_token: string;
  signature_data: string | null;
  signed_at: string | null;
  signed_by_name: string;
  signed_by_ip: string | null;
  created_at: string;
  updated_at: string;
}

export interface QuoteInput {
  deal?: number | null;
  customer?: number | null;
  lead?: number | null;
  client_name?: string;
  client_address?: string;
  client_phone?: string;
  duration?: string;
  overview?: string;
  payment_schedule?: { milestone: string; amount: number }[];
  timeline?: { phase: string; description: string }[];
  client_responsibilities?: string[];
  exclusions?: string[];
  terms_conditions?: string[];
  title: string;
  content?: string;
  currency?: string;
  status?: string;
  valid_until?: string;
  items: QuoteLineItem[];
}

export interface QuoteTemplate {
  id: string;
  company?: CompanySummary;
  name: string;
  title: string;
  duration?: string;
  overview?: string;
  items?: QuoteLineItem[] | any[];
  payment_schedule?: { milestone: string; amount: number }[];
  timeline?: { phase: string; description: string }[];
  client_responsibilities?: string[];
  exclusions?: string[];
  terms_conditions?: string[];
  is_default: boolean;
  created_at?: string;
  updated_at?: string;
}

export type QuoteTemplateInput = Omit<QuoteTemplate, "id" | "company" | "created_at" | "updated_at">;

export interface InvoiceLineItem {
  id?: number;
  product?: number;
  name: string;
  description?: string;
  quantity: number;
  unit_price: string;
  tax_rate: string;
  hsn_sac_code?: string;
  unit?: string;
  subtotal?: string;
  tax_amount?: string;
  total?: string;
}

export interface Invoice {
  id: number;
  company: CompanySummary;
  deal: number | null;
  deal_details?: {
    id: number;
    title: string;
  };
  customer: number;
  customer_details?: {
    name: string;
    company: string | null;
    email: string | null;
    phone: string | null;
    address?: string | null;
    custom_data?: {
      address?: string | null;
      [key: string]: any;
    };
  };
  invoice_number: string;
  currency?: string;
  status: "draft" | "sent" | "partially_paid" | "paid" | "overdue" | "void";
  issue_date: string;
  due_date: string | null;
  subtotal: string;
  discount_type?: "flat" | "percent";
  discount_value?: string;
  discount_amount?: string;
  tax_amount: string;
  total: string;
  amount_paid?: string;
  amount_due?: string;
  payments?: any[];
  settings?: any;
  payment_methods?: any[];
  items: InvoiceLineItem[];
  public_token: string;
  signature_data: string | null;
  signed_at: string | null;
  signed_by_name: string;
  signed_by_ip: string | null;
  created_at: string;
  updated_at: string;
}

export interface InvoiceInput {
  invoice_number?: string;
  deal?: number;
  customer: number;
  currency?: string;
  status?: string;
  due_date?: string;
  terms?: string;
  items: InvoiceLineItem[];
}

export interface DeliveryNoteItem {
  id?: number;
  product?: number | null;
  name: string;
  description?: string;
  quantity: number | string;
  unit?: string;
  remarks?: string;
}

export interface DeliveryNote {
  id: number;
  company: CompanySummary;
  customer: number | null;
  customer_details?: {
    id: number;
    name: string;
    email?: string;
    phone?: string;
    custom_data?: { address?: string | null; [key: string]: any };
  } | null;
  customer_name: string;
  customer_email: string;
  customer_phone: string;
  source_invoice?: number | null;
  source_quote?: number | null;
  source_order?: number | null;
  source_info?: { type: "invoice" | "quote" | "order"; id: number; number: string } | null;
  delivery_note_number: string;
  reference_number: string;
  delivery_date: string;
  delivery_address: string;
  status: "draft" | "dispatched" | "in_transit" | "delivered" | "cancelled";
  driver_name: string;
  vehicle_number: string;
  notes: string;
  terms: string;
  public_token: string;
  delivered_by_name: string;
  received_by_name: string;
  received_at: string | null;
  receiver_signature: string;
  items: DeliveryNoteItem[];
  settings?: any;
  created_by_name?: string | null;
  created_at: string;
  updated_at: string;
}

export interface DeliveryNoteInput {
  delivery_note_number?: string;
  customer?: number | null;
  customer_name?: string;
  customer_email?: string;
  customer_phone?: string;
  source_invoice?: number | null;
  source_quote?: number | null;
  source_order?: number | null;
  reference_number?: string;
  delivery_date?: string;
  delivery_address?: string;
  status?: string;
  driver_name?: string;
  vehicle_number?: string;
  notes?: string;
  terms?: string;
  delivered_by_name?: string;
  received_by_name?: string;
  items: DeliveryNoteItem[];
}

export interface CustomFieldDefinition {
  id: number;
  company: CompanySummary;
  model_name: "lead" | "customer" | "deal";
  name: string;
  label: string;
  field_type: "text" | "number" | "boolean" | "date";
  required: boolean;
  created_at: string;
  updated_at: string;
}

export interface CustomFieldDefinitionInput {
  model_name: "lead" | "customer" | "deal";
  name: string;
  label: string;
  field_type: "text" | "number" | "boolean" | "date";
  required?: boolean;
}

export interface WorkflowRule {
  id: number;
  company: CompanySummary;
  name: string;
  trigger_event: "deal_won" | "deal_lost" | "lead_qualified";
  action_type: "create_task" | "send_notification";
  action_payload: {
    task_title?: string;
    due_days_offset?: number;
    notification_title?: string;
    notification_body?: string;
  };
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface WorkflowRuleInput {
  name: string;
  trigger_event: "deal_won" | "deal_lost" | "lead_qualified";
  action_type: "create_task" | "send_notification";
  action_payload: {
    task_title?: string;
    due_days_offset?: number;
    notification_title?: string;
    notification_body?: string;
  };
  is_active?: boolean;
}

export interface WorkflowStep {
  id?: number;
  order: number;
  delay_minutes: number;
  action_type: "create_task" | "send_notification" | "send_email";
  action_payload: any;
  email_template?: number | null;
}

export interface WorkflowSequence {
  id: number;
  company: CompanySummary;
  name: string;
  trigger_event: "lead_created" | "lead_qualified";
  stop_on_statuses: string[];
  steps: WorkflowStep[];
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface WorkflowSequenceInput {
  name: string;
  trigger_event: "lead_created" | "lead_qualified";
  stop_on_statuses?: string[];
  steps: WorkflowStep[];
  is_active?: boolean;
}

export interface SMTPConfig {
  id: number;
  company?: CompanySummary;
  host: string;
  port: number;
  username: string;
  password?: string;
  use_tls: boolean;
  from_email: string;
}


export interface SMTPConfigInput {
  host: string;
  port: number;
  username: string;
  password?: string;
  use_tls: boolean;
  from_email: string;
}

export interface EmailTemplate {
  id: number;
  company?: CompanySummary;
  name: string;
  subject: string;
  body_content: string;
}

export interface EmailTemplateInput {
  name: string;
  subject: string;
  body_content: string;
}

export interface WebhookSubscription {
  id: number;
  company?: CompanySummary;
  target_url: string;
  secret_token: string;
  event_triggers: string[];
  is_active: boolean;
  created_at: string;
}

export interface WebhookSubscriptionInput {
  target_url: string;
  secret_token: string;
  event_triggers: string[];
  is_active?: boolean;
}

export interface WebhookDeliveryLog {
  id: number;
  subscription: number;
  event_type: string;
  payload: Record<string, any>;
  response_status: number | null;
  response_body: string;
  timestamp: string;
}

export interface EmailSendInput {
  subject: string;
  body: string;
  lead_id?: number;
  customer_id?: number;
  deal_id?: number;
  project_id?: number;
  to_email?: string;
  use_letterhead?: boolean;
}

export interface BreakLog {
  id: string;
  time_log: string;
  start_time: string;
  end_time: string | null;
  reason: string | null;
}

export interface TimeLog {
  id: string;
  user: number;
  user_email: string;
  user_full_name: string;
  company: number;
  clock_in: string;
  clock_out: string | null;
  work_location: "office" | "wfh" | "onsite" | "field";
  ip_address: string | null;
  latitude: string | number | null;
  longitude: string | number | null;
  notes: string | null;
  breaks: BreakLog[];
}

export interface AttendanceStatus {
  is_clocked_in: boolean;
  is_on_break: boolean;
  active_log: TimeLog | null;
  active_break: BreakLog | null;
  is_before_shift?: boolean;
  office_start_time?: string | null;
  office_end_time?: string | null;
  allow_clock_in_outside_shift?: boolean;
}

export interface LeaveRequest {
  id: string;
  user: number;
  user_email: string;
  user_full_name: string;
  company: number;
  leave_type: "annual" | "paid" | "sick" | "casual" | "half_day" | "unpaid";
  pay_status?: "paid" | "unpaid";
  status: "pending" | "approved" | "rejected";
  start_date: string;
  end_date: string;
  reason: string;
  attachment: string | null;
  approved_by: number | null;
  approved_by_name: string | null;
  manager_notes: string | null;
  created_at: string;
}

export interface ExpenseClaim {
  id: string;
  user: number;
  user_email: string;
  user_full_name: string;
  company: number;
  deal: number | null;
  deal_name: string | null;
  title: string;
  expense_type: "reimbursement" | "company_paid";
  expense_type_display?: string;
  category: "travel" | "meals" | "software" | "office" | "marketing" | "utilities" | "logistics" | "professional" | "misc";
  category_display?: string;
  merchant: string;
  amount: string;
  tax_amount?: string;
  expense_date: string;
  payment_method: "personal_card" | "company_card" | "company_netbanking" | "cash";
  payment_method_display?: string;
  is_billable: boolean;
  receipt: string | null;
  description: string | null;
  status: "pending" | "approved" | "rejected" | "settled";
  status_display?: string;
  approved_by: number | null;
  approved_by_name: string | null;
  approved_at?: string | null;
  manager_notes: string | null;
  settled_at?: string | null;
  settlement_reference?: string | null;
  created_at: string;
  updated_at?: string;
}

export interface OfficeAsset {
  id: string;
  company: number;
  assigned_to: number | null;
  assigned_to_email: string | null;
  assigned_to_name: string | null;
  name: string;
  serial_number: string | null;
  condition: "new" | "good" | "fair" | "damaged";
  purchase_date: string | null;
  created_at: string;
}

export interface EmailAccount {
  id: number;
  user?: UserSummary;
  provider: "google" | "outlook";
  email_address: string;
  is_active: boolean;
  created_at: string;
}

export interface EmailMessage {
  id: number;
  account: number;
  lead?: number | null;
  customer?: number | null;
  message_id: string;
  thread_id: string;
  direction: "inbound" | "outbound";
  from_address: string;
  to_addresses: string[];
  cc_addresses: string[];
  bcc_addresses: string[];
  subject: string;
  body_text: string;
  body_html: string;
  is_read: boolean;
  received_at: string;
  created_at: string;
}

export interface CalendarAccount {
  id: number;
  user?: UserSummary;
  provider: "google" | "outlook" | "apple";
  account_email: string;
  is_active: boolean;
  sync_conflicts: boolean;
  write_events: boolean;
  location_type: string;
  buffer_minutes: number;
  minimum_notice_hours: number;
  working_hours_start: string;
  working_hours_end: string;
  created_at: string;
}

export interface BookingLink {
  id: number;
  user?: UserSummary;
  slug: string;
  name: string;
  description: string;
  duration_minutes: number;
  is_active: boolean;
  created_at: string;
}

export interface Campaign {
  id: number;
  company?: any;
  company_id?: number;
  name: string;
  subject: string;
  from_name?: string;
  from_email?: string;
  body_html: string;
  status: "draft" | "sending" | "completed";
  target_audience: string;
  sent_count: number;
  failed_count: number;
  created_by?: UserSummary;
  created_at: string;
  sent_at: string | null;
}

export interface CampaignInput {
  name: string;
  subject: string;
  from_name?: string;
  from_email?: string;
  body_html: string;
  target_audience: string;
}

export interface TicketComment {
  id: number;
  ticket: number;
  author: UserSummary | null;
  body: string;
  is_internal: boolean;
  created_at: string;
}

export interface Ticket {
  id: number;
  company: CompanySummary;
  customer: number | null;
  subject: string;
  description: string;
  status: "open" | "in_progress" | "waiting" | "resolved" | "closed";
  priority: "low" | "medium" | "high" | "urgent";
  assigned_to: UserSummary | null;
  comments: TicketComment[];
  created_at: string;
  updated_at: string;
}

export interface TicketInput {
  customer?: number | null;
  subject: string;
  description: string;
  status?: string;
  priority?: string;
  assigned_to_id?: number | null;
}

export interface TicketCommentInput {
  body: string;
  is_internal?: boolean;
}

export interface Project {
  id: number;
  company_id: number;
  name: string;
  description: string;
  status: string;
  category?: string;
  start_date: string | null;
  deadline: string | null;
  customer?: Customer;
  deal?: Deal;
  members: UserSummary[];
  progress?: number;
  custom_data?: any;
  created_at: string;
  updated_at: string;
}

export interface ProjectInput {
  name: string;
  description?: string;
  status?: string;
  category?: string;
  start_date?: string | null;
  deadline?: string | null;
  customer_id?: number | null;
  deal_id?: number | null;
  member_ids?: number[];
  custom_data?: any;
}

export interface Timesheet {
  id: number;
  company_id: number;
  user_display: UserSummary;
  project_id?: number | null;
  project_name?: string;
  task_id?: number | null;
  task_name?: string;
  date: string;
  hours: string | number;
  description: string | null;
  status: "draft" | "submitted" | "approved" | "rejected";
  approved_by_display?: UserSummary | null;
  created_at: string;
  updated_at: string;
}

export interface TimesheetInput {
  project_id?: number | null;
  task_id?: number | null;
  date: string;
  hours: number | string;
  description?: string;
  status?: "draft" | "submitted" | "approved" | "rejected";
}

export interface Vendor {
  id: number;
  name: string;
  email: string | null;
  phone: string | null;
  address: string | null;
  tax_id: string | null;
  custom_data: Record<string, any>;
  created_at: string;
  updated_at: string;
}

export interface PurchaseOrderItem {
  id?: number;
  description: string;
  quantity: number;
  unit_price: number;
  tax_rate: number;
  total: number;
}

export interface PurchaseOrder {
  id: number;
  po_number: string;
  vendor: number;
  vendor_details?: Vendor;
  assigned_to: number | null;
  assigned_to_details?: UserSummary | null;
  issue_date: string;
  expected_delivery_date: string | null;
  status: "draft" | "pending_approval" | "approved" | "sent" | "billed" | "cancelled";
  subtotal: string;
  tax_amount: string;
  total_amount: string;
  notes: string | null;
  terms_conditions: string | null;
  delivery_address: string | null;
  items: PurchaseOrderItem[];
  created_at: string;
  updated_at: string;
}

export interface BillItem {
  id: number;
  description: string;
  quantity: string;
  unit_price: string;
  tax_rate: string;
  total: string;
}

export interface Bill {
  id: number;
  bill_number: string;
  vendor: number;
  vendor_details?: Vendor;
  purchase_order: number | null;
  purchase_order_details?: PurchaseOrder | null;
  bill_date: string;
  due_date: string | null;
  status: "draft" | "open" | "partial" | "paid" | "cancelled";
  subtotal: string;
  tax_amount: string;
  total_amount: string;
  amount_paid: string;
  amount_due: string;
  notes: string | null;
  items: BillItem[];
  created_at: string;
  updated_at: string;
}

export interface DailyReport {
  id: string;
  user: number;
  user_email: string;
  user_full_name: string;
  user_avatar?: string;
  company: string;
  date: string;
  content: string;
  automated_stats?: Record<string, any>;
  sentiment?: string;
  blockers?: string;
  next_day_plan?: string;
  created_at: string;
  updated_at: string;
}

export interface DailyReportInput {
  date?: string;
  content: string;
  automated_stats?: Record<string, any>;
  sentiment?: string;
  blockers?: string;
  next_day_plan?: string;
}

export interface DailyReportMatrixDayItem {
  status: 'submitted' | 'covered' | 'half_day' | 'half_day_submitted' | 'half_day_covered' | 'missed' | 'leave' | 'day_off' | 'holiday' | 'future';
  covered_in_date?: string;
  date: string;
  report_id?: string;
  sentiment?: string;
  snippet?: string;
  label?: string;
  worked?: boolean;
  is_half_day?: boolean;
}

export interface DailyReportMatrixCounts {
  submitted: number;
  missed: number;
  leave: number;
  half_day?: number;
  day_off: number;
  holiday: number;
  expected_working_days: number;
}

export interface DailyReportMatrixUser {
  id: string;
  name: string;
  email: string;
  role: string;
  designation: string;
  avatar: string;
  days: Record<string, DailyReportMatrixDayItem>;
  counts: DailyReportMatrixCounts;
  compliance_rate: number;
}

export interface DailyReportMatrixResponse {
  month: number;
  year: number;
  days_in_month: number;
  today: string;
  matrix: DailyReportMatrixUser[];
}

export interface PerformerRanking {
  rank: number;
  user_id: string;
  name: string;
  role: string;
  score: number;
  badge?: string;
  highlights?: string[];
  strengths?: string[];
  feedback?: string;
  daily_attendance_days?: number;
  reports_submitted?: number;
}

export interface AIMonthlyPerformanceResponse {
  has_analysis: boolean;
  id?: string;
  month: number;
  year: number;
  executive_summary?: string;
  rankings?: PerformerRanking[];
  generated_at?: string;
  generated_by?: string;
  detail?: string;
}

export interface BillInput {
  vendor: number;
  purchase_order?: number | null;
  bill_date: string;
  due_date?: string | null;
  status: string;
  subtotal: number;
  tax_amount: number;
  total_amount: number;
  amount_paid?: number;
  notes?: string | null;
  items: Omit<BillItem, "id">[];
}

export interface PurchaseOrderInput {
  vendor: number;
  assigned_to?: number | null;
  issue_date: string;
  expected_delivery_date?: string | null;
  status?: string;
  subtotal: number;
  tax_amount: number;
  total_amount: number;
  notes?: string;
  terms_conditions?: string;
  delivery_address?: string;
  items: PurchaseOrderItem[];
}
