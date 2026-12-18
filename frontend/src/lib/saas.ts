import { api, storeTokens } from "@/lib/api";

// ── Types ─────────────────────────────────────────────────────────────────────

export type Health = { score: number; label: "healthy" | "attention" | "at_risk" };
export type PlanKey = "free" | "starter" | "pro" | "enterprise";

export type TenantRow = {
  id: string;
  name: string;
  slug: string;
  status: "active" | "trial" | "suspended" | string;
  country: string;
  currency: string;
  created_at: string;
  trial_ends_at: string | null;
  plan: PlanKey;
  plan_display: string;
  billing_period: "monthly" | "yearly" | string;
  subscription_active: boolean;
  expires_at: string | null;
  mrr: number;
  users: number;
  active_users: number;
  active_users_30d: number;
  max_users: number;
  last_active: string | null;
  last_login: string | null;
  subscription_expired: boolean;
  usage: { leads: number; deals: number; customers: number; invoices: number; quotes: number };
  records_30d: number;
  owner: { id: number; name: string; email: string } | null;
  health: Health;
};

export type SaasUser = {
  id: number;
  name: string;
  email: string;
  role: string;
  designation: string;
  company: { id: string; name: string } | null;
  workspaces?: { id: string; name: string; role: string; is_primary: boolean }[];
  is_active: boolean;
  is_staff: boolean;
  is_superuser: boolean;
  last_login: string | null;
  date_joined: string;
};

export type AuditEntry = {
  id: number;
  action: string;
  summary: string;
  actor: string;
  company?: { id: string; name: string } | null;
  ip_address?: string | null;
  details?: Record<string, unknown>;
  created_at: string;
};

export type Page<T> = { count: number; page: number; page_size: number; results: T[] };

export type SaasStats = {
  kpis: {
    mrr: number;
    arr: number;
    new_mrr_30d: number;
    paying_tenants: number;
    arpa: number;
    total_tenants: number;
    active_tenants: number;
    trial_tenants: number;
    suspended_tenants: number;
    new_tenants_30d: number;
    new_tenants_change: number | null;
    total_users: number;
    active_users_7d: number;
    active_users_30d: number;
    new_users_30d: number;
    new_users_change: number | null;
    paid_share: number;
    open_support_tickets?: number;
    currency: string;
  };
  series: { month: string; new_tenants: number; new_users: number; total_tenants: number; mrr: number; new_mrr: number }[];
  plan_mix: { plan: PlanKey; label: string; tenants: number; mrr: number }[];
  status_mix: Record<string, number>;
  expiring_trials: TenantRow[];
  at_risk: TenantRow[];
  top_tenants: TenantRow[];
  recent_signups: TenantRow[];
  recent_logins: SaasUser[];
  recent_audit: AuditEntry[];
  movements: RevenueMovements | null;
  mrr_history: { date: string; mrr: number; paying: number; tenants: number }[];
  win_back: TenantRow[];
  lifecycle: { emails_enabled: boolean; auto_suspend_enabled: boolean; grace_days: number; last_run: string | null };
  generated_at: string;
};

export type RevenueMovements = {
  from: string;
  to: string;
  days: number;
  start_mrr: number;
  end_mrr: number;
  new: number;
  expansion: number;
  contraction: number;
  churned: number;
  net: number;
  new_count: number;
  expansion_count: number;
  contraction_count: number;
  churned_count: number;
  churn_rate: number | null;
  trial_conversion: number | null;
  trials_converted: number;
  trials_at_start: number;
  churned_tenants: { id: string; name: string; mrr: number }[];
};

export type LifecycleSummary = {
  emails: number;
  reminders: { company: string; kind: string; emails: number }[];
  suspended: string[];
  emails_enabled: boolean;
  auto_suspend_enabled: boolean;
};

export type TenantDetail = TenantRow & {
  contact: { email: string; website: string; address: string; timezone: string; domain: string };
  modules: Record<string, boolean>;
  limits: Record<"users" | "leads_this_month" | "deals_this_month", { used: number; max: number }>;
  invoiced: { currency: string; total: number; count: number }[];
  activity: { month: string; leads: number; deals: number; invoices: number }[];
  recent_records: { type: string; title: string; created_at: string }[];
  team: SaasUser[];
  audit: AuditEntry[];
};

export type PlanRow = {
  key: PlanKey;
  name: string;
  max_users: number;
  max_leads_monthly: number;
  max_deals_monthly: number;
  max_leads_yearly: number;
  max_deals_yearly: number;
  price_monthly: number;
  price_yearly: number;
  defaults: Omit<PlanRow, "key" | "name" | "defaults" | "customised" | "tenants" | "mrr">;
  customised: boolean;
  tenants: number;
  mrr: number;
};

export type BillingData = {
  summary: { mrr: number; arr: number; monthly_mrr: number; yearly_mrr: number; expiring_30d: number; paying: number };
  plans: PlanRow[];
  subscriptions: Page<{
    id: number;
    company: { id: string; name: string; status: string };
    plan: PlanKey;
    plan_display: string;
    billing_period: string;
    is_active: boolean;
    expires_at: string | null;
    days_remaining: number | null;
    mrr: number;
    razorpay: boolean;
    created_at: string;
  }>;
};

// ── API ───────────────────────────────────────────────────────────────────────

type Params = Record<string, string | number | undefined | null>;
const clean = (p: Params) => Object.fromEntries(Object.entries(p).filter(([, v]) => v !== undefined && v !== null && v !== ""));

export type PlatformSupportReply = {
  id: number;
  author_name: string;
  author_email?: string;
  is_admin_reply: boolean;
  body: string;
  created_at: string;
};

export type PlatformSupportTicket = {
  id: number;
  subject: string;
  message: string;
  status: "open" | "in_progress" | "resolved" | "closed" | string;
  priority: "low" | "medium" | "high" | "urgent" | string;
  company: { id: string; name: string } | null;
  submitted_by: { id: number | null; name: string; email: string };
  assigned_to: { id: number; name: string; email: string } | null;
  admin_notes: string;
  reply_count: number;
  resolved_at: string | null;
  created_at: string;
  updated_at: string;
  replies?: PlatformSupportReply[];
};

export type WorkspaceTicketComment = {
  id: number;
  author_name: string;
  author_email?: string;
  is_internal: boolean;
  body: string;
  created_at: string;
};

export type WorkspaceTicket = {
  id: number;
  subject: string;
  description: string;
  status: string;
  priority: string;
  company: { id: string; name: string } | null;
  customer: { id: number; name: string; email: string } | null;
  assigned_to: { id: number; name: string; email: string } | null;
  comment_count: number;
  created_at: string;
  updated_at: string;
  comments?: WorkspaceTicketComment[];
};

export type SaasWorkspaceTicketPage = Page<WorkspaceTicket> & {
  counts: { all: number; open: number; in_progress: number; waiting: number; resolved: number; closed: number; unlinked: number };
};

export type DataImportPreviewResult = {
  company: { id: string; name: string };
  files_read: string[];
  summary: {
    customers_new: number;
    customers_matched: number;
    vendors_new: number;
    vendors_matched: number;
    products_new: number;
    products_matched: number;
    invoices_to_import: number;
    quotes_to_import: number;
    bills_to_import: number;
    purchase_orders_to_import: number;
    expenses_to_import: number;
    duplicates_skipped: number;
    salaries_skipped: number;
    proforma_skipped: number;
    payment_in_skipped: number;
    payment_out_skipped: number;
    total_sales_amount: string;
    total_received_amount: string;
    total_pending_amount: string;
    total_bills_amount: string;
    total_bills_paid_amount: string;
    total_bills_pending_amount: string;
    total_expense_amount: string;
  };
  spender_mapping: {
    vyapar_payment_type: string;
    matched_crm_user: string | null;
    expense_type: string;
    payment_method: string;
    count: number;
    total: string;
  }[];
  duplicates: { kind: string; ref: string; party: string; amount: string; reason: string }[];
  anomalies: { kind: string; ref: string; detail: string }[];
  sample_invoices: { invoice_number: string; date: string; party: string; total: string; received: string; balance: string; items_count: number }[];
  sample_quotes: { quote_number: string; date: string; party: string; total: string; items_count: number }[];
  sample_bills: { vendor_reference: string; date: string; vendor: string; total: string; paid: string; balance: string; items_count: number; kind: string }[];
  sample_products: { name: string; sku: string; hsn_sac_code: string; unit: string; price: string; tax_rate: string }[];
  sample_expenses: { ref: string; date: string; title: string; category: string; spender: string; amount: string }[];
};

export type DataImportCommitResult = {
  company: { id: string; name: string };
  imported: {
    customers: number;
    vendors: number;
    products: number;
    invoices: number;
    quotes: number;
    bills: number;
    purchase_orders: number;
    expenses: number;
    duplicates_skipped: number;
  };
  anomalies: { kind: string; ref: string; detail: string }[];
};

export type SaasSupportTicketPage = Page<PlatformSupportTicket> & {
  counts: { all: number; open: number; in_progress: number; resolved: number; closed: number };
};

export const saasApi = {
  stats: () => api.get<SaasStats>("/saas/stats/").then((r) => r.data),
  tenants: (p: Params) => api.get<Page<TenantRow>>("/saas/tenants/", { params: clean(p) }).then((r) => r.data),
  tenant: (id: string) => api.get<TenantDetail>(`/saas/tenants/${id}/`).then((r) => r.data),
  tenantAction: (id: string, action: "change-plan" | "extend-trial" | "suspend" | "reactivate", body: Record<string, unknown> = {}) =>
    api.post<TenantRow>(`/saas/tenants/${id}/${action}/`, body).then((r) => r.data),
  tenantBulk: (ids: string[], action: "suspend" | "reactivate") => api.post("/saas/tenants/bulk/", { ids, action }).then((r) => r.data),
  users: (p: Params) => api.get<Page<SaasUser>>("/saas/users/", { params: clean(p) }).then((r) => r.data),
  userWorkspaces: (id: number) =>
    api.get<{ user: SaasUser; companies: { id: string; name: string; slug: string; status: string }[] }>(`/saas/users/${id}/workspaces/`).then((r) => r.data),
  updateUserWorkspaces: (id: number, memberships: { company_id: string; role: string }[]) =>
    api.put<SaasUser>(`/saas/users/${id}/workspaces/`, { memberships }).then((r) => r.data),
  setUserActive: (id: number, is_active: boolean) => api.patch<SaasUser>(`/saas/users/${id}/`, { is_active }).then((r) => r.data),
  userBulk: (ids: number[], action: "activate" | "deactivate") => api.post("/saas/users/bulk/", { ids, action }).then((r) => r.data),
  billing: (p: Params) => api.get<BillingData>("/saas/billing/", { params: clean(p) }).then((r) => r.data),
  updatePlans: (body: Record<string, Partial<Record<string, number>> | null>) => api.patch("/saas/billing/plans/", body).then((r) => r.data),
  audit: (p: Params) => api.get<Page<AuditEntry>>("/saas/audit/", { params: clean(p) }).then((r) => r.data),
  settings: () => api.get("/saas/settings/").then((r) => r.data),
  runLifecycle: () => api.post<LifecycleSummary>("/saas/lifecycle/run/").then((r) => r.data),
  lifecycleEvents: (p: Params) =>
    api.get<Page<{ id: number; kind: string; key: string; detail: string; created_at: string; company: { id: string; name: string } }>>("/saas/lifecycle/events/", { params: clean(p) }).then((r) => r.data),
  updateSettings: (body: Record<string, unknown>) => api.patch("/saas/settings/", body).then((r) => r.data),
  supportTickets: (p: Params) => api.get<SaasSupportTicketPage>("/saas/support-tickets/", { params: clean(p) }).then((r) => r.data),
  supportTicket: (id: number) => api.get<PlatformSupportTicket>(`/saas/support-tickets/${id}/`).then((r) => r.data),
  updateSupportTicket: (id: number, body: Record<string, unknown>) =>
    api.patch<PlatformSupportTicket>(`/saas/support-tickets/${id}/`, body).then((r) => r.data),
  replySupportTicket: (id: number, body: { body: string; status?: string }) =>
    api.post<PlatformSupportTicket>(`/saas/support-tickets/${id}/reply/`, body).then((r) => r.data),
  deleteSupportTicket: (id: number) => api.delete(`/saas/support-tickets/${id}/`),
  workspaceTickets: (p: Params) => api.get<SaasWorkspaceTicketPage>("/saas/workspace-tickets/", { params: clean(p) }).then((r) => r.data),
  workspaceTicket: (id: number) => api.get<WorkspaceTicket>(`/saas/workspace-tickets/${id}/`).then((r) => r.data),
  updateWorkspaceTicket: (id: number, body: Record<string, unknown>) =>
    api.patch<WorkspaceTicket>(`/saas/workspace-tickets/${id}/`, body).then((r) => r.data),
  replyWorkspaceTicket: (id: number, body: { body: string; status?: string; is_internal?: boolean }) =>
    api.post<WorkspaceTicket>(`/saas/workspace-tickets/${id}/reply/`, body).then((r) => r.data),
  dataImport: (tenantId: string, formData: FormData) =>
    api.post<DataImportPreviewResult | DataImportCommitResult>(`/saas/tenants/${tenantId}/data-import/`, formData, {
      headers: { "Content-Type": "multipart/form-data" },
    }).then((r) => r.data),
};

/** Download a CSV export (authenticated) as a file. */
export async function downloadCsv(path: string, params: Params, filename: string) {
  const res = await api.get(path, { params: clean(params), responseType: "blob" });
  const url = URL.createObjectURL(res.data as Blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

// ── Impersonation ("Login as tenant") ─────────────────────────────────────────

const BACKUP_KEY = "lumeo_admin_backup";
export const IMPERSONATION_KEY = "lumeo_impersonation";

export type ImpersonationInfo = {
  user: { id: number; name: string; email: string };
  company: { id: string; name: string };
  started_at: string;
  expires_in_hours: number;
};

export function getImpersonation(): ImpersonationInfo | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = localStorage.getItem(IMPERSONATION_KEY);
    return raw ? (JSON.parse(raw) as ImpersonationInfo) : null;
  } catch {
    return null;
  }
}

export async function startImpersonation(userId: number) {
  const { data } = await api.post<{
    access: string;
    refresh: string;
    user: ImpersonationInfo["user"];
    company: ImpersonationInfo["company"];
    expires_in_hours: number;
  }>(`/saas/users/${userId}/impersonate/`);
  // Keep the admin's own session so "Return to admin" can restore it.
  const backup = {
    access: localStorage.getItem("lumeo_access_token") || sessionStorage.getItem("lumeo_access_token"),
    refresh: localStorage.getItem("lumeo_refresh_token") || sessionStorage.getItem("lumeo_refresh_token"),
  };
  localStorage.setItem(BACKUP_KEY, JSON.stringify(backup));
  sessionStorage.removeItem("lumeo_access_token");
  sessionStorage.removeItem("lumeo_refresh_token");
  storeTokens({ access: data.access, refresh: data.refresh }, true);
  const info: ImpersonationInfo = { user: data.user, company: data.company, started_at: new Date().toISOString(), expires_in_hours: data.expires_in_hours };
  localStorage.setItem(IMPERSONATION_KEY, JSON.stringify(info));
  window.location.href = "/dashboard";
}

/** Restore the admin session. Returns false when there was nothing to restore. */
export function restoreAdminSession(): boolean {
  if (typeof window === "undefined") return false;
  const raw = localStorage.getItem(BACKUP_KEY);
  const info = getImpersonation();
  localStorage.removeItem(IMPERSONATION_KEY);
  localStorage.removeItem(BACKUP_KEY);
  if (!raw) return false;
  try {
    const backup = JSON.parse(raw) as { access: string | null; refresh: string | null };
    if (!backup.access) return false;
    storeTokens({ access: backup.access, refresh: backup.refresh || undefined } as any, true);
    if (info) {
      // Best-effort audit entry, sent with the restored admin token.
      void api.post("/saas/impersonation/end/", { user_id: info.user.id }).catch(() => undefined);
    }
    return true;
  } catch {
    return false;
  }
}

export async function endImpersonation() {
  const info = getImpersonation();
  const restored = restoreAdminSession();
  window.location.href = restored ? (info ? `/saas/companies/${info.company.id}` : "/saas") : "/login";
}

// ── Formatting ────────────────────────────────────────────────────────────────

export function inr(n: number, compact = false) {
  if (compact && Math.abs(n) >= 1000) {
    if (Math.abs(n) >= 1e7) return `₹${(n / 1e7).toFixed(2)}Cr`;
    if (Math.abs(n) >= 1e5) return `₹${(n / 1e5).toFixed(2)}L`;
    return `₹${(n / 1e3).toFixed(1)}k`;
  }
  return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: n % 1 === 0 ? 0 : 2 }).format(n);
}

export function relTime(iso: string | null | undefined) {
  if (!iso) return "Never";
  const diff = Date.now() - new Date(iso).getTime();
  const m = Math.round(diff / 60000);
  if (m < 1) return "Just now";
  if (m < 60) return `${m}m ago`;
  const h = Math.round(m / 60);
  if (h < 24) return `${h}h ago`;
  const d = Math.round(h / 24);
  if (d < 30) return `${d}d ago`;
  const mo = Math.round(d / 30);
  return mo < 12 ? `${mo}mo ago` : `${Math.round(mo / 12)}y ago`;
}

export function shortDate(iso: string | null | undefined) {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

export function daysUntil(iso: string | null | undefined) {
  if (!iso) return null;
  return Math.ceil((new Date(iso).getTime() - Date.now()) / 86_400_000);
}
