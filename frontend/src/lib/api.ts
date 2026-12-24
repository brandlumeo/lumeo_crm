import axios, { AxiosError, type InternalAxiosRequestConfig } from "axios";

import { clearBaseCurrency, setBaseCurrency } from "@/lib/utils";

import type {
  CompanyDetail,
  Customer,
  CustomerInput,
  Deal,
  DealInput,
  Lead,
  LeadInput,
  ServiceCategory,
  ServiceCategoryInput,
  ListParams,
  LoginPayload,
  Notification,
  Note,
  NoteInput,
  PaginatedResponse,
  PlanDetail,
  Subscription,
  Task,
  TaskInput,
  TokenPair,
  UnreadCount,
  UserProfile,
  TeamData,
  TeamInvitation,
  SearchData,
  Activity,
  ActivityInput,
  Attachment,
  Product,
  ProductInput,
  Quote,
  QuoteInput,
  QuoteTemplate,
  QuoteTemplateInput,
  Invoice,
  InvoiceInput,
  CustomFieldDefinition,
  CustomFieldDefinitionInput,
  WorkflowRule,
  WorkflowRuleInput,
  SMTPConfig,
  SMTPConfigInput,
  EmailTemplate,
  EmailTemplateInput,
  WorkflowSequence,
  WorkflowSequenceInput,
  WebhookSubscription,
  WebhookSubscriptionInput,
  WebhookDeliveryLog,
  EmailSendInput,
  TimeLog,
  BreakLog,
  LeaveRequest,
  ExpenseClaim,
  OfficeAsset,
  AttendanceStatus,
  EmailAccount,
  EmailMessage,
  CalendarAccount,
  BookingLink,
  Campaign,
  CampaignInput,
  Ticket,
  TicketInput,
  TicketComment,
  TicketCommentInput,
  Project,
  ProjectInput,
  Timesheet,
  TimesheetInput,
  DailyReportMatrixResponse,
  AIMonthlyPerformanceResponse,
} from "@/lib/types";

// Hybrid auth pattern:
//   - Access token  → sessionStorage (cleared on browser close, not localStorage)
//   - Refresh token → HttpOnly cookie set by backend (never readable by JS)
//   - lumeo_session → plain cookie set by backend, read by Next.js middleware
const ACCESS_TOKEN_KEY = "lumeo_access_token";


// C5 fix: Validate NEXT_PUBLIC_API_URL at startup.
// In production (NODE_ENV=production) a missing URL would silently point to localhost and break everything.
const rawApiUrl = process.env.NEXT_PUBLIC_API_URL?.trim();

if (!rawApiUrl) {
  if (process.env.NODE_ENV === "production") {
    throw new Error(
      "[Lumeo] NEXT_PUBLIC_API_URL is not set. " +
      "Set it to your backend API URL (e.g. https://api.yourdomain.com/api/v1) " +
      "before building for production."
    );
  } else {
    // Development fallback with visible warning
    console.warn(
      "[Lumeo] NEXT_PUBLIC_API_URL is not set. Falling back to http://127.0.0.1:8000/api/v1 for development."
    );
  }
}

const apiBaseUrl = rawApiUrl ?? "http://127.0.0.1:8000/api/v1";

export const api = axios.create({
  baseURL: apiBaseUrl,
  headers: {
    Accept: "application/json",
  },
  // Must be true so the browser sends HttpOnly cookies with every request
  withCredentials: true,
});

const endpoints = {
  token: "/accounts/token/",
  refresh: "/accounts/token/refresh/",
  register: "/accounts/register/",
  me: "/accounts/me/",
  switchWorkspace: "/accounts/switch-workspace/",
  password: "/accounts/password/",
  currentCompany: "/companies/current/",
  leads: "/crm/leads/",
  customers: "/crm/customers/",
  deals: "/crm/deals/",
  projects: "/crm/projects/",
  timesheets: "/crm/timesheets/",
  tasks: "/crm/tasks/",
  notes: "/crm/notes/",
  activities: "/crm/activities/",
  attachments: "/crm/attachments/",
  products: "/crm/products/",
  quotes: "/crm/quotes/",
  quoteTemplates: "/crm/quote-templates/",
  invoices: "/crm/invoices/",
  customFields: "/crm/custom-fields/",
  workflowRules: "/crm/workflow-rules/",
  workflowSequences: "/crm/workflow-sequences/",
  currentSubscription: "/subscriptions/current/",
  planCatalogue: "/subscriptions/plans/",
  checkoutSubscription: "/subscriptions/checkout/",
  verifySubscription: "/subscriptions/verify/",
  requestSetup: "/subscriptions/request-setup/",
  notifications: "/notifications/",
  notificationsUnreadCount: "/notifications/unread-count/",
  notificationsMarkRead: "/notifications/mark-read/",
  counts: "/crm/counts/",
  team: "/accounts/team/",
  invites: "/accounts/invites/",
  acceptInvite: "/accounts/invites/accept/",
  search: "/crm/search/",
  smtpConfig: "/crm/smtp-config/",
  emailTemplates: "/crm/email-templates/",
  webhookSubscriptions: "/crm/webhooks/subscriptions/",
  webhookLogs: "/crm/webhooks/logs/",
  emailsSend: "/crm/emails/send/",
  logout: "/accounts/logout/",
  passwordResetRequest: "/accounts/password-reset/",
  passwordResetConfirm: "/accounts/password-reset/confirm/",
  attendanceStatus: "/attendance/status/",
  attendancePunchIn: "/attendance/punch-in/",
  attendancePunchOut: "/attendance/punch-out/",
  attendanceBreakStart: "/attendance/break-start/",
  attendanceBreakEnd: "/attendance/break-end/",
  attendanceHistory: "/attendance/history/",
  attendanceMatrix: "/attendance/matrix/",
  attendanceLeaves: "/attendance/leaves/",
  attendanceExpenses: "/attendance/expenses/",
  attendanceAssets: "/attendance/assets/",
  attendanceHolidays: "/attendance/holidays/",
  emailAccounts: "/crm/email-accounts/",
  emailMessages: "/crm/email-messages/",
  calendarAccounts: "/crm/calendar-accounts/",
  bookingLinks: "/crm/booking-links/",
  campaigns: "/crm/campaigns/",
  tickets: "/crm/tickets/",
  orders: "/crm/orders/",
  deliveryNotes: "/crm/delivery-notes/",
  events: "/crm/events/",
  notices: "/crm/notices/",
  income: "/crm/income/",
} as const;

function isBrowser() {
  return typeof window !== "undefined";
}// ── Auth helpers ─────────────────────────────────────────────────────────────
//
// Hybrid pattern + Local Storage Fallback:
//  • Access token  → sessionStorage
//  • Refresh token → localStorage (to bypass third-party cookie blocking) + HttpOnly cookie
//  • lumeo_session → plain cookie (for Next.js middleware)

export function getAccessToken(): string | null {
  if (!isBrowser()) return null;
  return localStorage.getItem(ACCESS_TOKEN_KEY) || sessionStorage.getItem(ACCESS_TOKEN_KEY);
}

export function storeTokens(tokens: TokenPair, rememberMe = true): void {
  if (!isBrowser()) return;
  // New session (login, invite, impersonation…) may belong to another company:
  // drop the cached currency so it is re-read from that company's settings.
  clearBaseCurrency();

  if (rememberMe) {
    sessionStorage.removeItem(ACCESS_TOKEN_KEY);
    sessionStorage.removeItem("lumeo_refresh_token");
    localStorage.setItem(ACCESS_TOKEN_KEY, tokens.access);
    if (tokens.refresh) {
      localStorage.setItem("lumeo_refresh_token", tokens.refresh);
    }
  } else {
    localStorage.removeItem(ACCESS_TOKEN_KEY);
    localStorage.removeItem("lumeo_refresh_token");
    sessionStorage.setItem(ACCESS_TOKEN_KEY, tokens.access);
    if (tokens.refresh) {
      sessionStorage.setItem("lumeo_refresh_token", tokens.refresh);
    }
  }
  
  // Set the lumeo_session indicator cookie on the frontend domain so Next.js middleware detects it across decoupled domains
  const maxAge = rememberMe ? "max-age=2592000;" : "";
  document.cookie = `lumeo_session=1; path=/; ${maxAge} SameSite=Lax; Secure`;
}

export async function clearSession(): Promise<void> {
  if (!isBrowser()) return;
  // Signing out (or the session expiring) while a platform admin is "logged in as" a tenant
  // returns them to their own admin session instead of the login page.
  if (localStorage.getItem("lumeo_impersonation")) {
    const { endImpersonation } = await import("@/lib/saas");
    await endImpersonation();
    return;
  }
  sessionStorage.removeItem(ACCESS_TOKEN_KEY);
  localStorage.removeItem(ACCESS_TOKEN_KEY);
  sessionStorage.removeItem("lumeo_refresh_token");
  localStorage.removeItem("lumeo_refresh_token");
  clearBaseCurrency();
  document.cookie = "lumeo_session=; path=/; expires=Thu, 01 Jan 1970 00:00:00 GMT; SameSite=Lax; Secure";
  // Tell backend to clear the HttpOnly refresh cookie
  try {
    await axios.post(
      `${apiBaseUrl}${endpoints.logout}`,
      {},
      { withCredentials: true },
    );
  } catch {
    // best-effort
  }
  if (window.location.pathname !== "/login") {
    window.location.href = "/login";
  }
}

// ── Axios interceptors ────────────────────────────────────────────────────────

// "expired" = the server rejected the session (sign in again).
// "offline" = network error / server waking up / 5xx: keep the session and try later.
type RefreshResult = string | "expired" | "offline";
let refreshPromise: Promise<RefreshResult> | null = null;

const SESSION_EXPIRED: RefreshResult = "expired";
const SESSION_OFFLINE: RefreshResult = "offline";

async function refreshOnce(): Promise<RefreshResult> {
  try {
    const refreshToken = localStorage.getItem("lumeo_refresh_token") || sessionStorage.getItem("lumeo_refresh_token");

    // Refresh endpoint reads the HttpOnly lumeo_refresh cookie OR the refresh body param
    // returns a new access and refresh token in the response body.
    const { data } = await axios.post<{ access: string; refresh?: string }>(
      `${apiBaseUrl}${endpoints.refresh}`,
      { refresh: refreshToken || undefined },
      { withCredentials: true, timeout: 60000 },
    );
    if (data.access) {
      if (localStorage.getItem(ACCESS_TOKEN_KEY) !== null || localStorage.getItem("lumeo_refresh_token") !== null) {
        localStorage.setItem(ACCESS_TOKEN_KEY, data.access);
        if (data.refresh) {
          localStorage.setItem("lumeo_refresh_token", data.refresh);
        }
        // "Stay signed in": keep the frontend session cookie alive as long as the session is used.
        document.cookie = "lumeo_session=1; path=/; max-age=2592000; SameSite=Lax; Secure";
      } else {
        sessionStorage.setItem(ACCESS_TOKEN_KEY, data.access);
        if (data.refresh) {
          sessionStorage.setItem("lumeo_refresh_token", data.refresh);
        }
      }
      return data.access;
    }
    return SESSION_EXPIRED;
  } catch (err) {
    const status = (err as AxiosError)?.response?.status;
    // Only a definite "no" from the server ends the session.
    if (status === 400 || status === 401 || status === 403) return SESSION_EXPIRED;
    return SESSION_OFFLINE;
  }
}

async function silentTokenRefresh(): Promise<RefreshResult> {
  // Retry transient failures (e.g. the API server cold-starting) before giving up.
  for (let attempt = 0; attempt < 3; attempt++) {
    const result = await refreshOnce();
    if (result !== SESSION_OFFLINE) return result;
    await new Promise((r) => setTimeout(r, 2000 * (attempt + 1)));
  }
  return SESSION_OFFLINE;
}

function isUsableToken(t: RefreshResult | null | undefined): t is string {
  return !!t && t !== SESSION_EXPIRED && t !== SESSION_OFFLINE;
}


/** Returns true if the JWT access token expires within `bufferSeconds` seconds. */
function isTokenExpiringSoon(bufferSeconds = 120): boolean {
  const token = getAccessToken();
  if (!token) return false;
  try {
    const payload = JSON.parse(atob(token.split('.')[1]));
    if (!payload?.exp) return false;
    return payload.exp * 1000 - Date.now() < bufferSeconds * 1000;
  } catch {
    return false;
  }
}

// Request: inject access token as Authorization header.
// If the token is about to expire, proactively refresh it first to avoid
// a cascade of 401 errors from simultaneous requests.
api.interceptors.request.use(async (config) => {
  const isAuthEndpoint =
    config.url?.includes(endpoints.token) ||
    config.url?.includes(endpoints.refresh) ||
    config.url?.includes(endpoints.register) ||
    config.url?.includes(endpoints.passwordResetRequest);

  config.headers = config.headers ?? {};

  if (!isAuthEndpoint) {
    const token = getAccessToken();
    const hasSession = isBrowser() && document.cookie.includes("lumeo_session");
    const needsRefresh = (!token && hasSession) || isTokenExpiringSoon(120);

    // Proactively refresh if token is expiring within 2 minutes or missing but session exists
    if (needsRefresh) {
      refreshPromise ??= silentTokenRefresh().finally(() => {
        refreshPromise = null;
      });
      const freshToken = await refreshPromise;
      if (isUsableToken(freshToken)) {
        config.headers.Authorization = `Bearer ${freshToken}`;
      } else if (token) {
        config.headers.Authorization = `Bearer ${token}`;
      }
      // If refresh failed, fall through and let the response interceptor handle the 401
    } else if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
  }

  // Prevent browser caching for GET requests (specifically for settings/matrix endpoints)
  if (config.method?.toLowerCase() === 'get') {
    config.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate';
    config.headers['Pragma'] = 'no-cache';
    config.headers['Expires'] = '0';
  }

  return config;
});

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const originalRequest = error.config as
      | (InternalAxiosRequestConfig & { _retry?: boolean })
      | undefined;

    if (error.response?.status === 503 && (error.response?.data as any)?.code === "maintenance_mode") {
      if (isBrowser() && window.location.pathname !== "/maintenance") {
        window.location.href = "/maintenance";
      }
      return Promise.reject(error);
    }

    if (
      !originalRequest ||
      originalRequest._retry ||
      error.response?.status !== 401 ||
      originalRequest.url?.includes(endpoints.token) ||
      originalRequest.url?.includes(endpoints.refresh)
    ) {
      return Promise.reject(error);
    }

    originalRequest._retry = true;

    refreshPromise ??= silentTokenRefresh().finally(() => {
      refreshPromise = null;
    });

    const newToken = await refreshPromise;

    if (newToken === SESSION_EXPIRED) {
      await clearSession();
      return Promise.reject(error);
    }
    if (!isUsableToken(newToken)) {
      // Server unreachable for now: keep the user signed in; the next request will retry.
      return Promise.reject(error);
    }

    originalRequest.headers = originalRequest.headers ?? {};
    originalRequest.headers.Authorization = `Bearer ${newToken}`;
    return api(originalRequest);
  },
);


function cleanParams(params?: ListParams | Record<string, unknown>) {
  if (!params) {
    return undefined;
  }

  return Object.fromEntries(
    Object.entries(params).filter(([, value]) => {
      if (value === undefined || value === null) {
        return false;
      }
      if (typeof value === "string") {
        return value.trim().length > 0;
      }
      return true;
    }),
  );
}

async function listPage<T>(path: string, params?: ListParams) {
  const { data } = await api.get<PaginatedResponse<T>>(path, {
    params: cleanParams(params),
  });
  return data;
}

async function fetchAllPages<T>(path: string, params?: ListParams) {
  const results: T[] = [];
  let page = 1;

  while (true) {
    const data = await listPage<T>(path, { ...params, page });
    results.push(...data.results);

    if (!data.next) {
      break;
    }

    page += 1;
  }

  return results;
}

export async function login(payload: LoginPayload) {
  const { rememberMe, ...apiPayload } = payload;
  const { data } = await api.post<any>(endpoints.token, apiPayload);
  if (data.two_factor_required) {
    return data;
  }
  storeTokens(data, rememberMe);
  return data;
}

export async function verify2FA(payload: {
  username: string;
  password: string;
  two_factor_code: string;
  rememberMe?: boolean;
}) {
  const { rememberMe, ...apiPayload } = payload;
  const { data } = await api.post<TokenPair>("/accounts/token/verify-2fa/", apiPayload);
  storeTokens(data, rememberMe);
  return data;
}

export async function register(payload: Record<string, string>) {
  const { data } = await api.post<TokenPair>(endpoints.register, payload);
  storeTokens(data);
  return data;
}

export async function fetchMe() {
  const { data } = await api.get<UserProfile>(endpoints.me);
  return data;
}

export async function switchWorkspace(companyId: string) {
  const { data } = await api.post<{ access: string; refresh: string; user: UserProfile }>(
    endpoints.switchWorkspace,
    { company_id: companyId },
  );
  const rememberMe = isBrowser() ? Boolean(localStorage.getItem(ACCESS_TOKEN_KEY)) : true;
  storeTokens({ access: data.access, refresh: data.refresh }, rememberMe);
  return data.user;
}

export async function fetchCurrentCompany() {
  const { data } = await api.get<CompanyDetail>(endpoints.currentCompany);
  setBaseCurrency(data?.currency);
  return data;
}

export async function fetchLeadPage(params?: ListParams) {
  return listPage<Lead>(endpoints.leads, params);
}

export async function fetchCustomerPage(params?: ListParams) {
  return listPage<Customer>(endpoints.customers, params);
}

export async function fetchDealPage(params?: ListParams) {
  return listPage<Deal>(endpoints.deals, params);
}

export async function fetchTaskPage(params?: ListParams) {
  return listPage<Task>(endpoints.tasks, params);
}

export async function fetchNotePage(params?: ListParams) {
  return listPage<Note>(endpoints.notes, params);
}

export async function fetchAllLeads(params?: ListParams) {
  return fetchAllPages<Lead>(endpoints.leads, params);
}

export async function fetchAllCustomers(params?: ListParams) {
  return fetchAllPages<Customer>(endpoints.customers, params);
}

export async function fetchAllDeals(params?: ListParams) {
  return fetchAllPages<Deal>(endpoints.deals, params);
}

export async function fetchAllTasks(params?: ListParams) {
  return fetchAllPages<Task>(endpoints.tasks, params);
}

export async function fetchAllNotes(params?: ListParams) {
  return fetchAllPages<Note>(endpoints.notes, params);
}

export async function createLead(payload: LeadInput) {
  const { data } = await api.post<Lead>(endpoints.leads, payload);
  return data;
}

export async function scoreLead(id: number) {
  const { data } = await api.post<Lead>(`${endpoints.leads}${id}/predictive_score/`);
  return data;
}

export async function updateLead(id: number, payload: Partial<LeadInput>) {
  const { data } = await api.patch<Lead>(`${endpoints.leads}${id}/`, payload);
  return data;
}

export async function deleteLead(id: number) {
  await api.delete(`${endpoints.leads}${id}/`);
}

export async function convertLead(id: number) {
  const { data } = await api.post<{ message: string, customer_id: number, deal_id: number }>(`${endpoints.leads}${id}/convert/`);
  return data;
}

export async function importLeads(file: File) {
  const formData = new FormData();
  formData.append("file", file);
  const { data } = await api.post(`${endpoints.leads}import-csv/`, formData, {
    headers: {
      "Content-Type": "multipart/form-data",
    },
  });
  return data;
}

export async function exportLeads() {
  const response = await api.get(`${endpoints.leads}export-csv/`, {
    responseType: "blob",
  });
  const url = window.URL.createObjectURL(new Blob([response.data]));
  const link = document.createElement("a");
  link.href = url;
  link.setAttribute("download", "leads_export.csv");
  document.body.appendChild(link);
  link.click();
  link.remove();
}

export async function createCustomer(payload: CustomerInput) {
  const { data } = await api.post<Customer>(endpoints.customers, payload);
  return data;
}

export async function patchCustomer(id: number | string, payload: Partial<CustomerInput>) {
  const { data } = await api.patch<Customer>(`${endpoints.customers}${id}/`, payload);
  return data;
}

export async function deleteCustomer(id: number | string) {
  await api.delete(`${endpoints.customers}${id}/`);
}

export async function inviteCustomerToPortal(id: number) {
  const { data } = await api.post<{ status: string; message: string; credentials: { email: string; password: string } }>(
    `${endpoints.customers}${id}/invite-portal/`
  );
  return data;
}

// ------------------------------------------------------------------
// Projects
// ------------------------------------------------------------------

export async function fetchProjects(params?: Record<string, any>) {
  const { data } = await api.get<{ count: number; next: string | null; previous: string | null; results: Project[] }>(
    endpoints.projects,
    { params }
  );
  return data;
}

export async function fetchProject(id: number) {
  const { data } = await api.get<Project>(`${endpoints.projects}${id}/`);
  return data;
}

export async function createProject(payload: ProjectInput) {
  const { data } = await api.post<Project>(endpoints.projects, payload);
  return data;
}

export async function updateProject({ id, payload }: { id: number; payload: Partial<ProjectInput> }) {
  const { data } = await api.patch<Project>(`${endpoints.projects}${id}/`, payload);
  return data;
}

export async function deleteProject(id: number) {
  await api.delete(`${endpoints.projects}${id}/`);
}

export async function createDeal(payload: DealInput) {
  const { data } = await api.post<Deal>(endpoints.deals, payload);
  return data;
}

export async function patchDeal(id: number, payload: Partial<DealInput & { row_order: number }>) {
  const { data } = await api.patch<Deal>(`${endpoints.deals}${id}/`, payload);
  return data;
}

export async function createTask(payload: TaskInput) {
  const { data } = await api.post<Task>(endpoints.tasks, payload);
  return data;
}

export async function updateTask({ id, payload }: { id: number; payload: Partial<TaskInput> }) {
  const { data } = await api.patch<Task>(`${endpoints.tasks}${id}/`, payload);
  return data;
}

export async function deleteTask(id: number) {
  const { data } = await api.delete(`${endpoints.tasks}${id}/`);
  return data;
}

export async function createNote(payload: NoteInput) {
  const { data } = await api.post<Note>(endpoints.notes, payload);
  return data;
}

export async function updateNote(id: number, payload: Partial<NoteInput>) {
  const { data } = await api.patch<Note>(`${endpoints.notes}${id}/`, payload);
  return data;
}

export async function deleteNote(id: number) {
  await api.delete(`${endpoints.notes}${id}/`);
}

export async function fetchActivities(params?: ListParams) {
  return listPage<Activity>(endpoints.activities, params);
}

export async function createActivity(payload: ActivityInput) {
  const { data } = await api.post<Activity>(endpoints.activities, payload);
  return data;
}

export async function deleteActivity(id: number) {
  await api.delete(`${endpoints.activities}${id}/`);
}

export async function updateActivity(id: number, payload: Partial<ActivityInput>) {
  const { data } = await api.patch<Activity>(`${endpoints.activities}${id}/`, payload);
  return data;
}

export async function fetchLead(id: number) {
  const { data } = await api.get<Lead>(`${endpoints.leads}${id}/`);
  return data;
}

export async function fetchDeal(id: number) {
  const { data } = await api.get<Deal>(`${endpoints.deals}${id}/`);
  return data;
}

export async function fetchCustomer(id: number) {
  const { data } = await api.get<Customer>(`${endpoints.customers}${id}/`);
  return data;
}

export async function fetchAttachments(params?: ListParams) {
  return listPage<Attachment>(endpoints.attachments, params);
}

export async function uploadAttachment(payload: FormData) {
  const { data } = await api.post<Attachment>(endpoints.attachments, payload, {
    headers: {
      "Content-Type": "multipart/form-data",
    },
  });
  return data;
}

export async function fetchProducts(params?: ListParams) {
  return listPage<Product>(endpoints.products, params);
}

export async function createProduct(payload: ProductInput) {
  const { data } = await api.post<Product>(endpoints.products, payload);
  return data;
}

export async function updateProduct(id: number, payload: Partial<ProductInput>) {
  const { data } = await api.patch<Product>(`${endpoints.products}${id}/`, payload);
  return data;
}

export async function deleteProduct(id: number) {
  await api.delete(`${endpoints.products}${id}/`);
}




export async function fetchCrmCounts() {
  try {
    const { data } = await api.get<{
      leads: number;
      customers: number;
      deals: number;
      tasks: number;
      notes: number;
      products: number;
    }>(endpoints.counts);
    return data;
  } catch {
    return { leads: 0, customers: 0, deals: 0, tasks: 0, notes: 0, products: 0 };
  }
}

export async function fetchCurrentSubscription() {
  const { data } = await api.get<Subscription>(endpoints.currentSubscription);
  return data;
}

export async function fetchPlanCatalogue() {
  const { data } = await api.get<PlanDetail[]>(endpoints.planCatalogue);
  return data;
}

export async function fetchNotifications(params?: { unreadOnly?: boolean; date?: string; limit?: number; offset?: number }) {
  let url = endpoints.notifications;
  const searchParams = new URLSearchParams();
  if (params?.unreadOnly) searchParams.append("unread", "true");
  if (params?.date) searchParams.append("date", params.date);
  if (params?.limit) searchParams.append("limit", String(params.limit));
  if (params?.offset) searchParams.append("offset", String(params.offset));
  
  if (searchParams.toString()) url += `?${searchParams.toString()}`;
  
  const { data } = await api.get<PaginatedResponse<Notification>>(url);
  return data;
}

export async function fetchUnreadCount() {
  const { data } = await api.get<UnreadCount>(endpoints.notificationsUnreadCount);
  return data;
}

export async function markNotificationsRead(ids?: number[]) {
  const { data } = await api.post<{ marked_read: number }>(
    endpoints.notificationsMarkRead,
    ids ? { ids } : {},
  );
  return data;
}

export async function fetchTeam(): Promise<TeamData> {
  const { data } = await api.get<TeamData>(endpoints.team);
  return data;
}

export async function inviteTeamMember(payload: {
  email: string;
  role: string;
  first_name?: string;
  last_name?: string;
  designation?: string;
  department?: string;
  personal_message?: string;
}): Promise<TeamInvitation> {
  const { data } = await api.post<TeamInvitation>(endpoints.invites, payload);
  return data;
}

export async function removeTeamMember(id: number): Promise<void> {
  await api.delete(`${endpoints.team}${id}/`);
}

export async function resetTeamMemberPassword(id: number): Promise<{ detail: string; temporary_password: string }> {
  const { data } = await api.post<{ detail: string; temporary_password: string }>(`${endpoints.team}${id}/reset-password/`);
  return data;
}

export async function fetchInviteDetails(token: string): Promise<any> {
  const { data } = await axios.get(apiBaseUrl + endpoints.acceptInvite, { params: { token } });
  return data;
}

export async function acceptInvite(payload: any): Promise<TokenPair> {
  // Not authenticated, use direct axios instance
  const { data } = await axios.post<TokenPair>(apiBaseUrl + endpoints.acceptInvite, payload);
  return data;
}

export async function searchCrm(query: string): Promise<SearchData> {
  const { data } = await api.get<SearchData>(endpoints.search, { params: { q: query } });
  return data;
}

export async function updateProfile(payload: Partial<UserProfile>) {
  const { data } = await api.put<UserProfile>(endpoints.me, payload);
  return data;
}

export async function updatePassword(payload: any) {
  const { data } = await api.put(endpoints.password, payload);
  return data;
}

export async function updateCompany(payload: Partial<CompanyDetail>) {
  const { data } = await api.put<CompanyDetail>(endpoints.currentCompany, payload);
  // The page that saved shows the new value itself; pages opened next format with it.
  setBaseCurrency(data?.currency, { rerender: false });
  return data;
}

// Invoice Settings
export const getInvoiceSettings = async () => {
  const res = await api.get<any>("/companies/invoice-settings/");
  return res.data || null;
};

export const updateInvoiceSettings = async ({ id, data }: { id?: number; data: any }) => {
  const res = await api.put(`/companies/invoice-settings/`, data);
  return res.data;
};

export async function fetchQuotes(params?: ListParams): Promise<PaginatedResponse<Quote>> {
  if (params?.page) {
    return listPage<Quote>(endpoints.quotes, params);
  }
  const results = await fetchAllPages<Quote>(endpoints.quotes, { page_size: 500, ...params });
  return { count: results.length, next: null, previous: null, results };
}

export async function createQuote(payload: QuoteInput) {
  const { data } = await api.post<Quote>(endpoints.quotes, payload);
  return data;
}

export async function fetchQuoteTemplates(params?: ListParams) {
  return listPage<QuoteTemplate>(endpoints.quoteTemplates, params);
}

export async function createQuoteTemplate(payload: QuoteTemplateInput) {
  const { data } = await api.post<QuoteTemplate>(endpoints.quoteTemplates, payload);
  return data;
}

export async function updateQuoteTemplate(id: string, payload: Partial<QuoteTemplateInput>) {
  const { data } = await api.patch<QuoteTemplate>(`${endpoints.quoteTemplates}${id}/`, payload);
  return data;
}

export async function deleteQuoteTemplate(id: string) {
  await api.delete(`${endpoints.quoteTemplates}${id}/`);
}

export async function fetchInvoices(params?: ListParams): Promise<PaginatedResponse<Invoice>> {
  if (params?.page) {
    return listPage<Invoice>(endpoints.invoices, params);
  }
  const results = await fetchAllPages<Invoice>(endpoints.invoices, { page_size: 500, ...params });
  return { count: results.length, next: null, previous: null, results };
}

export async function checkInvoiceNumber(invoiceNumber: string, excludeId?: number | null) {
  const params: Record<string, string | number> = { invoice_number: invoiceNumber };
  if (excludeId) params.exclude_id = excludeId;
  const { data } = await api.get<{ available: boolean; invoice_number: string; detail: string }>(
    `${endpoints.invoices}check-number/`,
    { params }
  );
  return data;
}

export async function fetchNextInvoiceNumber() {
  const { data } = await api.get<{ next_number: string }>(`${endpoints.invoices}next-number/`);
  return data.next_number;
}

export async function checkQuoteNumber(quoteNumber: string, excludeId?: number | null) {
  const params: Record<string, string | number> = { quote_number: quoteNumber };
  if (excludeId) params.exclude_id = excludeId;
  const { data } = await api.get<{ available: boolean; quote_number: string; detail: string }>(
    `${endpoints.quotes}check-number/`,
    { params }
  );
  return data;
}

export async function fetchNextQuoteNumber() {
  const { data } = await api.get<{ next_number: string }>(`${endpoints.quotes}next-number/`);
  return data.next_number;
}

export async function createInvoice(payload: InvoiceInput) {
  const { data } = await api.post<Invoice>(endpoints.invoices, payload);
  return data;
}

export async function openQuotePdfInNewTab(id: number) {
  const timestamp = new Date().getTime();
  const response = await api.get(`${endpoints.quotes}${id}/pdf/?t=${timestamp}`, {
    responseType: "blob",
  });
  const blob = new Blob([response.data], { type: "application/pdf" });
  const url = window.URL.createObjectURL(blob);
  window.open(url, "_blank");
  setTimeout(() => window.URL.revokeObjectURL(url), 60000);
}

export async function downloadQuotePdf(id: number, quoteNumber: string) {
  const timestamp = new Date().getTime();
  const response = await api.get(`${endpoints.quotes}${id}/pdf/?t=${timestamp}`, {
    responseType: "blob",
  });
  const blob = new Blob([response.data], { type: "application/pdf" });
  const url = window.URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.setAttribute("download", `Quote_${quoteNumber}.pdf`);
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => window.URL.revokeObjectURL(url), 60000);
}

export async function downloadInvoicePdf(id: number, invoiceNumber: string) {
  const timestamp = new Date().getTime();
  const response = await api.get(`${endpoints.invoices}${id}/pdf/?t=${timestamp}`, {
    responseType: "blob",
  });
  const blob = new Blob([response.data], { type: "application/pdf" });
  const url = window.URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.setAttribute("download", `Invoice_${invoiceNumber}.pdf`);
  document.body.appendChild(link);
  link.click();
  link.remove();
}

export async function downloadReceiptPdf(id: number, paymentId: number, receiptNumber: string) {
  const timestamp = new Date().getTime();
  const response = await api.get(`${endpoints.invoices}${id}/receipt_pdf/?payment_id=${paymentId}&t=${timestamp}`, {
    responseType: "blob",
  });
  const blob = new Blob([response.data], { type: "application/pdf" });
  const url = window.URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.setAttribute("download", `Receipt_${receiptNumber}.pdf`);
  document.body.appendChild(link);
  link.click();
  link.remove();
}

export async function fetchCustomFields(params?: ListParams) {
  return listPage<CustomFieldDefinition>(endpoints.customFields, params);
}

export async function createCustomField(payload: CustomFieldDefinitionInput) {
  const { data } = await api.post<CustomFieldDefinition>(endpoints.customFields, payload);
  return data;
}

export async function deleteCustomField(id: number) {
  await api.delete(`${endpoints.customFields}${id}/`);
}

export async function fetchWorkflowRules(params?: ListParams) {
  return listPage<WorkflowRule>(endpoints.workflowRules, params);
}

export async function createWorkflowRule(payload: WorkflowRuleInput) {
  const { data } = await api.post<WorkflowRule>(endpoints.workflowRules, payload);
  return data;
}

export async function updateWorkflowRule(id: number, payload: Partial<WorkflowRuleInput>) {
  const { data } = await api.patch<WorkflowRule>(`${endpoints.workflowRules}${id}/`, payload);
  return data;
}

export async function deleteWorkflowRule(id: number) {
  await api.delete(`${endpoints.workflowRules}${id}/`);
}

export async function fetchWorkflowSequences(params?: ListParams) {
  return listPage<WorkflowSequence>(endpoints.workflowSequences, params);
}

export async function createWorkflowSequence(payload: WorkflowSequenceInput) {
  const { data } = await api.post<WorkflowSequence>(endpoints.workflowSequences, payload);
  return data;
}

export async function updateWorkflowSequence(id: number, payload: Partial<WorkflowSequenceInput>) {
  const { data } = await api.patch<WorkflowSequence>(`${endpoints.workflowSequences}${id}/`, payload);
  return data;
}

export async function deleteWorkflowSequence(id: number) {
  await api.delete(`${endpoints.workflowSequences}${id}/`);
}

export async function createSubscriptionCheckout(payload: { plan_key: string; billing_period: "monthly" | "yearly" }) {
  const { data } = await api.post<{ subscription_id: string; key_id: string; is_mock: boolean; detail?: string }>(
    endpoints.checkoutSubscription,
    payload,
  );
  return data;
}

export async function verifySubscription(payload: {
  razorpay_payment_id: string;
  razorpay_subscription_id: string;
  razorpay_signature: string;
  plan_key: string;
  billing_period: "monthly" | "yearly";
}) {
  const { data } = await api.post<{ detail: string; subscription: Subscription }>(
    endpoints.verifySubscription,
    payload,
  );
  return data;
}

export async function reorderDeals(payload: { deals: { id: number; stage: string; row_order: number }[] }) {
  const { data } = await api.post<{ status: string }>(`${endpoints.deals}reorder/`, payload);
  return data;
}

export interface PremiumAnalyticsResponse {
  expected_pipeline_value: number;
  funnel: { stage: string; count: number; total_value: number; weighted_value: number }[];
  leaderboard: { username: string; total_closed: string; deal_count: number }[];
  win_loss: { won: number; lost: number; ratio: number };
  sales_velocity_days: number;
  revenue_by_month: { month: string; revenue: number }[];
  lead_conversion: { month: string; total: number; won: number; rate: number }[];
  revenue_forecast: { month: string; expected_revenue: number }[];
  daily_revenue: { date: string; revenue: number }[];
}

export async function fetchPremiumAnalytics() {
  const { data } = await api.get<PremiumAnalyticsResponse>("/crm/analytics/");
  return data;
}

export interface FinanceDashboardMonthData {
  month: number;
  name: string;
  full_name: string;
  inflow: number;
  payroll: number;
  bills: number;
  claims: number;
  outflow: number;
  net_profit: number;
  margin_pct: number;
  is_selected: boolean;
}

export interface FinanceDashboardTransaction {
  id: string;
  type: "inflow" | "payroll" | "bill" | "claim";
  category: string;
  title: string;
  amount: number;
  date: string;
  status: string;
  reference: string;
}

export interface FinanceDashboardResponse {
  year: number;
  month: number;
  month_name: string;
  kpis: {
    gross_inflow: number;
    total_outflow: number;
    net_profit: number;
    margin_pct: number;
    pending_receivables: number;
    pending_payables: number;
    payroll_expense: number;
    bills_expense: number;
    claims_expense: number;
  };
  expense_breakdown: {
    payroll: { amount: number; percentage: number };
    bills: { amount: number; percentage: number };
    claims: { amount: number; percentage: number };
  };
  annual_summary: {
    inflow: number;
    outflow: number;
    net_profit: number;
    margin_pct: number;
  };
  monthly_trends: FinanceDashboardMonthData[];
  recent_transactions: FinanceDashboardTransaction[];
  tx_scope?: string;
}

export async function fetchFinanceDashboard(params?: { year?: number; month?: number; tx_scope?: string }) {
  const query = new URLSearchParams();
  if (params?.year) query.set("year", params.year.toString());
  if (params?.month) query.set("month", params.month.toString());
  if (params?.tx_scope) query.set("tx_scope", params.tx_scope);
  const qs = query.toString() ? `?${query.toString()}` : "";
  const { data } = await api.get<FinanceDashboardResponse>(`/crm/finance-dashboard/${qs}`);
  return data;
}

export interface Income {
  id: number;
  company: string;
  title: string;
  amount: string | number;
  date: string;
  category: string;
  category_display: string;
  received_from: string;
  payment_method: string;
  reference: string;
  receipt?: string | null;
  notes: string;
  created_by?: string | null;
  created_by_name?: string;
  created_at: string;
  updated_at: string;
}

export type IncomeInput = {
  title: string;
  amount: number | string;
  date?: string;
  category?: string;
  received_from?: string;
  payment_method?: string;
  reference?: string;
  notes?: string;
  receipt?: File | null;
};

export async function fetchIncomes(params?: ListParams & { category?: string; payment_method?: string; year?: number; month?: number }): Promise<PaginatedResponse<Income>> {
  if (params?.page) {
    return listPage<Income>(endpoints.income, params);
  }
  const results = await fetchAllPages<Income>(endpoints.income, { page_size: 500, ...params });
  return { count: results.length, next: null, previous: null, results };
}

export async function createIncome(payload: IncomeInput | FormData) {
  if (payload instanceof FormData) {
    const { data } = await api.post<Income>(endpoints.income, payload, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    return data;
  }
  const { data } = await api.post<Income>(endpoints.income, payload);
  return data;
}

export async function updateIncome(id: number, payload: IncomeInput | FormData) {
  if (payload instanceof FormData) {
    const { data } = await api.patch<Income>(`${endpoints.income}${id}/`, payload, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    return data;
  }
  const { data } = await api.patch<Income>(`${endpoints.income}${id}/`, payload);
  return data;
}

export async function deleteIncome(id: number) {
  await api.delete(`${endpoints.income}${id}/`);
}

export async function fetchSMTPConfigs() {
  return fetchAllPages<SMTPConfig>(endpoints.smtpConfig);
}

export async function createSMTPConfig(payload: SMTPConfigInput) {
  const { data } = await api.post<SMTPConfig>(endpoints.smtpConfig, payload);
  return data;
}

export async function updateSMTPConfig(id: number, payload: Partial<SMTPConfigInput>) {
  const { data } = await api.patch<SMTPConfig>(`${endpoints.smtpConfig}${id}/`, payload);
  return data;
}

export async function fetchEmailTemplates() {
  return fetchAllPages<EmailTemplate>(endpoints.emailTemplates);
}

export async function createEmailTemplate(payload: EmailTemplateInput) {
  const { data } = await api.post<EmailTemplate>(endpoints.emailTemplates, payload);
  return data;
}

export async function deleteEmailTemplate(id: number) {
  await api.delete(`${endpoints.emailTemplates}${id}/`);
}

export async function fetchWebhookSubscriptions() {
  return fetchAllPages<WebhookSubscription>(endpoints.webhookSubscriptions);
}

export async function createWebhookSubscription(payload: WebhookSubscriptionInput) {
  const { data } = await api.post<WebhookSubscription>(endpoints.webhookSubscriptions, payload);
  return data;
}

export async function deleteWebhookSubscription(id: number) {
  await api.delete(`${endpoints.webhookSubscriptions}${id}/`);
}

export async function testWebhookSubscription(id: number) {
  const { data } = await api.post<WebhookDeliveryLog>(`${endpoints.webhookSubscriptions}${id}/test-event/`);
  return data;
}

export async function fetchWebhookDeliveryLogs() {
  return fetchAllPages<WebhookDeliveryLog>(endpoints.webhookLogs);
}

export type MySupportReply = {
  id: number;
  author_name: string;
  is_admin_reply: boolean;
  body: string;
  created_at: string;
};

export type MySupportTicket = {
  id: number;
  subject: string;
  message: string;
  status: string;
  priority: string;
  company_name: string;
  submitter_name: string;
  submitter_email: string;
  created_at: string;
  updated_at: string;
  replies: MySupportReply[];
};

export async function fetchMySupportTickets() {
  const { data } = await api.get<{ results: MySupportTicket[] }>("/accounts/contact-support/");
  return data.results;
}

export async function sendContactSupport(payload: { subject: string; message: string; priority?: string }) {
  const { data } = await api.post<{ detail: string; ticket_id?: number }>("/accounts/contact-support/", payload);
  return data;
}

export async function replyMySupportTicket(ticketId: number, body: string) {
  const { data } = await api.post<MySupportReply>(`/accounts/contact-support/${ticketId}/reply/`, { body });
  return data;
}

export async function sendEmail(payload: EmailSendInput) {
  const { data } = await api.post<{ status: string; to: string; subject: string }>(endpoints.emailsSend, payload);
  return data;
}

export async function sendTestLetterpad(toEmail?: string) {
  const { data } = await api.post<{ detail: string }>(`${endpoints.currentCompany}test-letterpad/`, {
    to_email: toEmail || undefined,
  });
  return data;
}

/** Request a password reset link — always resolves (never leaks whether email exists) */
export async function requestPasswordReset(email: string): Promise<{ detail: string }> {
  const { data } = await api.post<{ detail: string }>(endpoints.passwordResetRequest, { email });
  return data;
}

/** Confirm a password reset with uid + token from the email link */
export async function confirmPasswordReset(payload: {
  uid: string;
  token: string;
  password: string;
}): Promise<{ detail: string }> {
  const { data } = await api.post<{ detail: string }>(endpoints.passwordResetConfirm, payload);
  return data;
}

// ── Operational Operations (Attendance, Breaks, Leaves, Expenses, Assets) ──

export async function fetchAttendanceStatus() {
  const { data } = await api.get<AttendanceStatus>(endpoints.attendanceStatus);
  return data;
}

export async function punchIn(payload: {
  work_location: "office" | "wfh" | "onsite" | "field";
  latitude?: number | null;
  longitude?: number | null;
  accuracy?: number | null;
  notes?: string;
}) {
  const { data } = await api.post<TimeLog>(endpoints.attendancePunchIn, payload);
  return data;
}

export async function punchOut(payload: { notes?: string }) {
  const { data } = await api.post<TimeLog>(endpoints.attendancePunchOut, payload);
  return data;
}

export async function startBreak(payload: { reason?: string }) {
  const { data } = await api.post<BreakLog>(endpoints.attendanceBreakStart, payload);
  return data;
}

export async function endBreak() {
  const { data } = await api.post<BreakLog>(endpoints.attendanceBreakEnd);
  return data;
}

export async function fetchShiftHistory() {
  const { data } = await api.get<TimeLog[]>(endpoints.attendanceHistory);
  return data;
}

export async function fetchAttendanceMatrix(month: number, year: number) {
  const { data } = await api.get(`${endpoints.attendanceMatrix}?month=${month}&year=${year}`);
  return data;
}

export async function downloadAttendanceMatrixCSV(month: number, year: number) {
  const response = await api.get(`${endpoints.attendanceMatrix}?month=${month}&year=${year}&export=csv`, {
    responseType: 'blob',
  });
  
  const url = window.URL.createObjectURL(new Blob([response.data]));
  const link = document.createElement('a');
  link.href = url;
  
  const monthName = new Date(year, month - 1).toLocaleString('default', { month: 'long' });
  link.setAttribute('download', `Team_Attendance_Matrix_${monthName}_${year}.csv`);
  
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
}

export async function fetchLeaves(all?: boolean, params?: { status?: string; leave_type?: string; search?: string }) {
  const query = new URLSearchParams();
  if (all) query.append("all", "true");
  if (params?.status && params.status !== "all") query.append("status", params.status);
  if (params?.leave_type && params.leave_type !== "all") query.append("leave_type", params.leave_type);
  if (params?.search) query.append("search", params.search);

  const qs = query.toString();
  const url = qs ? `${endpoints.attendanceLeaves}?${qs}` : endpoints.attendanceLeaves;
  const { data } = await api.get<LeaveRequest[]>(url);
  return data;
}

export async function submitLeave(payload: {
  leave_type: "annual" | "paid" | "sick" | "casual" | "half_day" | "unpaid";
  start_date: string;
  end_date: string;
  reason: string;
  attachment?: File | null;
}) {
  if (payload.attachment) {
    const formData = new FormData();
    formData.append("leave_type", payload.leave_type);
    formData.append("start_date", payload.start_date);
    formData.append("end_date", payload.end_date);
    formData.append("reason", payload.reason);
    formData.append("attachment", payload.attachment);
    
    const { data } = await api.post<LeaveRequest>(endpoints.attendanceLeaves, formData, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    return data;
  }

  const { data } = await api.post<LeaveRequest>(endpoints.attendanceLeaves, payload);
  return data;
}


export async function reviewLeave(id: string, payload: {
  status: "approved" | "rejected";
  manager_notes?: string;
  pay_status?: "paid" | "unpaid";
}) {
  const { data } = await api.patch<LeaveRequest>(`${endpoints.attendanceLeaves}${id}/approve/`, payload);
  return data;
}

export async function updateLeave(
  id: string,
  payload: {
    leave_type?: "annual" | "paid" | "sick" | "casual" | "half_day" | "unpaid";
    start_date?: string;
    end_date?: string;
    reason?: string;
    attachment?: File | null;
  }
) {
  if (payload.attachment) {
    const formData = new FormData();
    if (payload.leave_type) formData.append("leave_type", payload.leave_type);
    if (payload.start_date) formData.append("start_date", payload.start_date);
    if (payload.end_date) formData.append("end_date", payload.end_date);
    if (payload.reason !== undefined) formData.append("reason", payload.reason);
    formData.append("attachment", payload.attachment);
    const { data } = await api.patch<LeaveRequest>(`${endpoints.attendanceLeaves}${id}/`, formData, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    return data;
  }
  const { attachment: _ignored, ...jsonPayload } = payload;
  const { data } = await api.patch<LeaveRequest>(`${endpoints.attendanceLeaves}${id}/`, jsonPayload);
  return data;
}

export async function deleteLeave(id: string) {
  await api.delete(`${endpoints.attendanceLeaves}${id}/`);
}

export async function fetchExpenses(all?: boolean) {
  const { data } = await api.get<ExpenseClaim[]>(
    all ? `${endpoints.attendanceExpenses}?all=true` : endpoints.attendanceExpenses
  );
  return data;
}

export async function submitExpense(formData: FormData) {
  const { data } = await api.post<ExpenseClaim>(endpoints.attendanceExpenses, formData);
  return data;
}

export async function reviewExpense(id: string, payload: { status: "approved" | "rejected"; manager_notes?: string }) {
  const { data } = await api.patch<ExpenseClaim>(`${endpoints.attendanceExpenses}${id}/approve/`, payload);
  return data;
}

export async function fetchAssets(params?: { unassigned?: boolean; assigned_to?: number }) {
  let url = endpoints.attendanceAssets;
  const parts: string[] = [];
  if (params?.unassigned) parts.push("unassigned=true");
  if (params?.assigned_to) parts.push(`assigned_to=${params.assigned_to}`);
  if (parts.length > 0) {
    url += `?${parts.join("&")}`;
  }
  const { data } = await api.get<OfficeAsset[]>(url);
  return data;
}

export async function createAsset(payload: any) {
  const { data } = await api.post<OfficeAsset>(endpoints.attendanceAssets, payload);
  return data;
}
export async function updateAsset(id: string, payload: any) {
  const { data } = await api.put<OfficeAsset>(`${endpoints.attendanceAssets}${id}/`, payload);
  return data;
}

export async function deleteAsset(id: string) {
  await api.delete(`${endpoints.attendanceAssets}${id}/`);
}

export async function fetchEmailAccounts(params?: ListParams) {
  return listPage<EmailAccount>(endpoints.emailAccounts, params);
}

export async function getOAuthUrl(provider: "google" | "outlook") {
  const { data } = await api.post<{ url: string }>(`${endpoints.emailAccounts}auth-url/`, { provider });
  return data;
}

export async function handleOAuthCallback(code: string) {
  const { data } = await api.post<EmailAccount>(`${endpoints.emailAccounts}callback/`, { code });
  return data;
}

export async function deleteEmailAccount(id: number) {
  await api.delete(`${endpoints.emailAccounts}${id}/`);
}

export async function fetchEmailMessages(params?: ListParams) {
  return listPage<EmailMessage>(endpoints.emailMessages, params);
}

export async function fetchCalendarAccounts(params?: ListParams) {
  return listPage<CalendarAccount>(endpoints.calendarAccounts, params);
}

export async function connectCalendarAccount(payload: { provider: "google" | "outlook" | "apple"; account_email?: string }) {
  const { data } = await api.post<CalendarAccount>(`${endpoints.calendarAccounts}connect/`, payload);
  return data;
}

export async function deleteCalendarAccount(id: number) {
  await api.delete(`${endpoints.calendarAccounts}${id}/`);
}

export async function updateCalendarAccount(id: number, payload: any) {
  const { data } = await api.patch<CalendarAccount>(`${endpoints.calendarAccounts}${id}/`, payload);
  return data;
}

export async function fetchBookingLinks(params?: ListParams) {
  return listPage<BookingLink>(endpoints.bookingLinks, params);
}

export async function createBookingLink(payload: Partial<BookingLink>) {
  const { data } = await api.post<BookingLink>(endpoints.bookingLinks, payload);
  return data;
}

export async function updateBookingLink(id: number, payload: Partial<BookingLink>) {
  const { data } = await api.patch<BookingLink>(`${endpoints.bookingLinks}${id}/`, payload);
  return data;
}

export async function deleteBookingLink(id: number) {
  await api.delete(`${endpoints.bookingLinks}${id}/`);
}

export async function fetchPublicBookingLink(slug: string) {
  // We use the basic fetch/axios directly if we want to avoid authentication headers,
  // but since we handle 401s globally, we might just bypass auth token attachment if we write a custom instance.
  // Actually, standard api.get will attach token if logged in, which is fine.
  const { data } = await api.get(`/crm/book/${slug}/`);
  return data;
}

export async function submitPublicBooking(slug: string, payload: { name: string; email: string; date: string; time: string }) {
  const { data } = await api.post(`/crm/book/${slug}/`, payload);
  return data;
}

export async function aiAssistantAction(payload: { action: "draft_email" | "summarize" | "executive_brief"; context?: string; prompt?: string }) {
  const { data } = await api.post<{ result: string }>(`/crm/ai/assistant/`, payload);
  return data;
}

export async function fetchCampaigns(params?: ListParams) {
  return listPage<Campaign>(endpoints.campaigns, params);
}

export async function createCampaign(payload: CampaignInput) {
  const { data } = await api.post<Campaign>(endpoints.campaigns, payload);
  return data;
}

export async function updateCampaign(id: number, payload: Partial<CampaignInput>) {
  const { data } = await api.patch<Campaign>(`${endpoints.campaigns}${id}/`, payload);
  return data;
}

export async function deleteCampaign(id: number) {
  await api.delete(`${endpoints.campaigns}${id}/`);
}

export async function sendCampaign(id: number) {
  const { data } = await api.post<{ message: string; sent: number; failed: number }>(`${endpoints.campaigns}${id}/send/`);
  return data;
}

export async function sendTestCampaign(id: number, email: string) {
  const { data } = await api.post<{ status: string }>(`${endpoints.campaigns}${id}/send-test/`, { email });
  return data;
}

export async function scheduleCampaign(id: number, scheduled_at: string) {
  const { data } = await api.post<{ status: string; scheduled_at: string }>(`${endpoints.campaigns}${id}/schedule/`, { scheduled_at });
  return data;
}

export async function fetchTickets(params?: ListParams) {
  return listPage<Ticket>(endpoints.tickets, params);
}

export async function fetchTicket(id: number) {
  const { data } = await api.get<Ticket>(`${endpoints.tickets}${id}/`);
  return data;
}

export async function createTicket(payload: TicketInput) {
  const { data } = await api.post<Ticket>(endpoints.tickets, payload);
  return data;
}

export async function updateTicket(id: number, payload: Partial<TicketInput>) {
  const { data } = await api.patch<Ticket>(`${endpoints.tickets}${id}/`, payload);
  return data;
}

export async function fetchTicketComments(ticketId: number) {
  const { data } = await api.get<TicketComment[]>(`${endpoints.tickets}${ticketId}/comments/`);
  return data;
}

export async function createTicketComment(ticketId: number, payload: TicketCommentInput) {
  const { data } = await api.post<TicketComment>(`${endpoints.tickets}${ticketId}/comments/`, payload);
  return data;
}

export async function deleteTicket(id: number) {
  await api.delete(`${endpoints.tickets}${id}/`);
}


export async function fetchPublicQuote(token: string) {
  const { data } = await api.get<Quote>(`/crm/public/quote/${token}/`);
  return data;
}

export async function signPublicQuote(token: string, payload: { signature_data: string; signed_by_name: string }) {
  const { data } = await api.post<{ message: string }>(`/crm/public/quote/${token}/`, payload);
  return data;
}

export async function fetchPublicInvoice(token: string) {
  const { data } = await api.get<Invoice>(`/crm/public/invoice/${token}/`);
  return data;
}

export async function signPublicInvoice(token: string, payload: { signature_data: string; signed_by_name: string }) {
  const { data } = await api.post<{ message: string }>(`/crm/public/invoice/${token}/`, payload);
  return data;
}

export async function payPublicInvoice(token: string) {
  const { data } = await api.post<{ order_id: string; amount: number; currency: string; key: string }>(`/crm/public/invoice/${token}/pay/`);
  return data;
}

export async function verifyPublicInvoicePayment(token: string, payload: { razorpay_payment_id: string; razorpay_order_id: string; razorpay_signature: string }) {
  const { data } = await api.post<{ message: string }>(`/crm/public/invoice/${token}/verify-payment/`, payload);
  return data;
}

export async function paypalPayPublicInvoice(token: string, payload: { return_url: string; cancel_url: string }) {
  const { data } = await api.post<{ order_id: string; approve_link?: string; client_id: string; environment: string; currency: string }>(`/crm/public/invoice/${token}/paypal/pay/`, payload);
  return data;
}

export async function verifyPaypalPublicInvoicePayment(token: string, payload: { paypal_order_id: string }) {
  const { data } = await api.post<{ message: string }>(`/crm/public/invoice/${token}/paypal/verify-payment/`, payload);
  return data;
}

// ── HR: Expenses ─────────────────────────────────────────────────────────────

export interface ExpenseClaimFilters {
  all?: boolean;
  status?: string;
  category?: string;
  expense_type?: string;
  year?: number;
  month?: number;
  is_billable?: boolean;
  search?: string;
}

export async function fetchExpenseClaims(params?: boolean | ExpenseClaimFilters) {
  const query = new URLSearchParams();
  if (typeof params === "boolean") {
    if (params) query.set("all", "true");
  } else if (params) {
    if (params.all) query.set("all", "true");
    if (params.status) query.set("status", params.status);
    if (params.category) query.set("category", params.category);
    if (params.expense_type) query.set("expense_type", params.expense_type);
    if (params.year) query.set("year", params.year.toString());
    if (params.month) query.set("month", params.month.toString());
    if (params.is_billable !== undefined) query.set("is_billable", params.is_billable.toString());
    if (params.search) query.set("search", params.search);
  }
  const qs = query.toString() ? `?${query.toString()}` : "";
  const { data } = await api.get<ExpenseClaim[]>(
    `${endpoints.attendanceExpenses}${qs}`
  );
  return data;
}

export async function createExpenseClaim(payload: FormData) {
  const { data } = await api.post<ExpenseClaim>(endpoints.attendanceExpenses, payload);
  return data;
}

export async function updateExpenseClaim(id: string, payload: FormData | Partial<ExpenseClaim>) {
  const { data } = await api.patch<ExpenseClaim>(`${endpoints.attendanceExpenses}${id}/`, payload);
  return data;
}

export async function deleteExpenseClaim(id: string) {
  const { data } = await api.delete(`${endpoints.attendanceExpenses}${id}/`);
  return data;
}

export async function approveExpenseClaim(
  id: string,
  payload: {
    status: "approved" | "rejected" | "settled";
    manager_notes?: string;
    settled_at?: string;
    settlement_reference?: string;
  }
) {
  const { data } = await api.patch<ExpenseClaim>(`${endpoints.attendanceExpenses}${id}/approve/`, payload);
  return data;
}

// ── HR: Office Assets ────────────────────────────────────────────────────────

export async function fetchOfficeAssets() {
  const { data } = await api.get<OfficeAsset[]>(endpoints.attendanceAssets);
  return data;
}

export async function createOfficeAsset(payload: any) {
  const { data } = await api.post<OfficeAsset>(endpoints.attendanceAssets, payload);
  return data;
}

export async function updateOfficeAsset(id: string, payload: any) {
  const { data } = await api.patch<OfficeAsset>(`${endpoints.attendanceAssets}${id}/`, payload);
  return data;
}

export async function deleteOfficeAsset(id: string) {
  await api.delete(`${endpoints.attendanceAssets}${id}/`);
}

export async function updateQuote(id: number, payload: any) {
  const { data } = await api.patch<Quote>(`${endpoints.quotes}${id}/`, payload);
  return data;
}

export async function deleteQuote(id: number) {
  await api.delete(`${endpoints.quotes}${id}/`);
}


export async function getInvoice(id: number) {
  const { data } = await api.get<Invoice>(`${endpoints.invoices}${id}/`);
  return data;
}

export async function updateInvoice(id: number, payload: any) {
  const { data } = await api.patch<Invoice>(`${endpoints.invoices}${id}/`, payload);
  return data;
}

export async function deleteInvoice(id: number) {
  await api.delete(`${endpoints.invoices}${id}/`);
}

export type InvoicePaymentPayload = {
  amount: number;
  payment_method: string;
  payment_date?: string;
  transaction_id?: string;
  notes?: string;
};

export async function addInvoicePayment(id: number, payload: InvoicePaymentPayload) {
  const { data } = await api.post(`${endpoints.invoices}${id}/add_payment/`, payload);
  return data;
}

export async function updateInvoicePayment(invoiceId: number, paymentId: number, payload: Partial<InvoicePaymentPayload>) {
  const { data } = await api.patch(`${endpoints.invoices}${invoiceId}/payments/${paymentId}/`, payload);
  return data;
}

export async function deleteInvoicePayment(invoiceId: number, paymentId: number) {
  const { data } = await api.delete(`${endpoints.invoices}${invoiceId}/payments/${paymentId}/`);
  return data;
}

export async function fetchHolidays() {
  const { data } = await api.get<any[]>(endpoints.attendanceHolidays);
  return data;
}

export async function createHoliday(payload: { name: string; date: string; description?: string }) {
  const { data } = await api.post<any>(endpoints.attendanceHolidays, payload);
  return data;
}

export async function deleteHoliday(id: string) {
  await api.delete(`${endpoints.attendanceHolidays}${id}/`);
}


export async function resetCustomerPassword(id: string) {
  const { data } = await api.post<{ credentials: { email: string; password: string } }>(`${endpoints.customers}${id}/reset-portal-password/`);
  return data;
}

// ── Orders ───────────────────────────────────────────────────────────────────

export async function fetchOrders(params?: ListParams) {
  return listPage<any>(endpoints.orders, params);
}

export async function createOrder(payload: any) {
  const { data } = await api.post<any>(endpoints.orders, payload);
  return data;
}

export async function updateOrder(id: number, payload: any) {
  const { data } = await api.patch<any>(`${endpoints.orders}${id}/`, payload);
  return data;
}

export async function deleteOrder(id: number) {
  await api.delete(`${endpoints.orders}${id}/`);
}

// ── Delivery Notes ───────────────────────────────────────────────────────────

export async function fetchDeliveryNotes(params?: ListParams) {
  return listPage<import("./types").DeliveryNote>(endpoints.deliveryNotes, params);
}

export async function createDeliveryNote(payload: import("./types").DeliveryNoteInput) {
  const { data } = await api.post<import("./types").DeliveryNote>(endpoints.deliveryNotes, payload);
  return data;
}

export async function createDeliveryNoteFromSource(payload: {
  source_type: "invoice" | "quote" | "order";
  source_id: number;
  delivery_date?: string;
  delivery_address?: string;
  reference_number?: string;
  delivery_note_number?: string;
  driver_name?: string;
  vehicle_number?: string;
  notes?: string;
}) {
  const { data } = await api.post<import("./types").DeliveryNote>(`${endpoints.deliveryNotes}from-source/`, payload);
  return data;
}

export async function checkDeliveryNoteNumber(number: string, excludeId?: number | null) {
  const { data } = await api.get<{ available: boolean; exists: boolean; number: string }>(
    `${endpoints.deliveryNotes}check-number/`,
    { params: { number, ...(excludeId ? { exclude_id: excludeId } : {}) } }
  );
  return data;
}

export async function updateDeliveryNote(id: number, payload: Partial<import("./types").DeliveryNoteInput>) {
  const { data } = await api.patch<import("./types").DeliveryNote>(`${endpoints.deliveryNotes}${id}/`, payload);
  return data;
}

export async function deleteDeliveryNote(id: number) {
  await api.delete(`${endpoints.deliveryNotes}${id}/`);
}

export async function fetchPublicDeliveryNote(token: string) {
  const { data } = await api.get<import("./types").DeliveryNote>(`/crm/public/delivery-note/${token}/`);
  return data;
}

export async function signPublicDeliveryNote(token: string, payload: { receiver_signature: string; received_by_name: string }) {
  const { data } = await api.post<{ message: string }>(`/crm/public/delivery-note/${token}/`, payload);
  return data;
}

// ── Events ───────────────────────────────────────────────────────────────────

export async function fetchEvents(params?: ListParams) {
  return listPage<any>(endpoints.events, params);
}

export async function fetchCalendarEvents(range: { start_from: string; start_before: string }) {
  return fetchAllPages<any>(endpoints.events, { ...range, ordering: "start_time,id" });
}

export async function createEvent(payload: any) {
  const { data } = await api.post<any>(endpoints.events, payload);
  return data;
}

export async function updateEvent(id: number, payload: any) {
  const { data } = await api.patch<any>(`${endpoints.events}${id}/`, payload);
  return data;
}

export async function deleteEvent(id: number) {
  await api.delete(`${endpoints.events}${id}/`);
}

export async function sendDailyScheduleEmail() {
  const { data } = await api.post<{ status: string; emails_sent: number; events_count: number }>(
    `${endpoints.events}send-daily-schedule/`
  );
  return data;
}

// ── Notices ───────────────────────────────────────────────────────────────────

export async function fetchNotices(params?: ListParams) {
  return listPage<any>(endpoints.notices, params);
}

export async function createNotice(payload: any) {
  const { data } = await api.post<any>(endpoints.notices, payload);
  return data;
}

export async function updateNotice(id: number, payload: any) {
  const { data } = await api.patch<any>(`${endpoints.notices}${id}/`, payload);
  return data;
}

export async function deleteNotice(id: number) {
  await api.delete(`${endpoints.notices}${id}/`);
}

// ── Setup Request ───────────────────────────────────────────────────────────────────

export async function requestSetup() {
  const { data } = await api.post<{ status: string; message: string }>(endpoints.requestSetup);
  return data;
}

// ── Payment Methods ───────────────────────────────────────────────────────────────────

export const getPaymentMethods = async () => {
  const res = await api.get<any[]>("/companies/payment-methods/");
  return res.data;
};

export const createPaymentMethod = async (data: any) => {
  const res = await api.post("/companies/payment-methods/", data);
  return res.data;
};

export const updatePaymentMethod = async ({ id, data }: { id: number; data: any }) => {
  const res = await api.put(`/companies/payment-methods/${id}/`, data);
  return res.data;
};

export const deletePaymentMethod = async (id: number) => {
  const res = await api.delete(`/companies/payment-methods/${id}/`);
  return res.data;
};



// ── Timesheets ──────────────────────────────────────────────────────────────
export async function fetchTimesheets(params?: Record<string, any>) {
  const { data } = await api.get<{ count: number; next: string | null; previous: string | null; results: Timesheet[] }>(
    endpoints.timesheets,
    { params }
  );
  return data;
}

export async function fetchTimesheet(id: number) {
  const { data } = await api.get<Timesheet>(`${endpoints.timesheets}${id}/`);
  return data;
}

export async function createTimesheet(payload: TimesheetInput) {
  const { data } = await api.post<Timesheet>(endpoints.timesheets, payload);
  return data;
}

export async function updateTimesheet({ id, payload }: { id: number; payload: Partial<TimesheetInput> }) {
  const { data } = await api.patch<Timesheet>(`${endpoints.timesheets}${id}/`, payload);
  return data;
}

export async function deleteTimesheet(id: number) {
  await api.delete(`${endpoints.timesheets}${id}/`);
}

// ── Tasks ───────────────────────────────────────────────────────────────────

export const fetchUnits = async () => {
  const res = await api.get("/companies/units/");
  return res.data;
};

export const createUnit = async (data: any) => {
  const res = await api.post("/companies/units/", data);
  return res.data;
};

export const updateUnit = async ({ id, data }: { id: number; data: any }) => {
  const res = await api.patch(`/companies/units/${id}/`, data);
  return res.data;
};

export const deleteUnit = async (id: number | string) => {
  const res = await api.delete(`/companies/units/${id}/`);
  return res.data;
};

// ── Service Categories ──────────────────────────────────────────────────────────

export const fetchServiceCategories = async () => {
  const res = await api.get<ServiceCategory[]>("/crm/service-categories/");
  return res.data;
};

export const createServiceCategory = async (data: ServiceCategoryInput) => {
  const res = await api.post<ServiceCategory>("/crm/service-categories/", data);
  return res.data;
};

export const updateServiceCategory = async ({ id, data }: { id: number; data: Partial<ServiceCategoryInput> }) => {
  const res = await api.patch<ServiceCategory>(`/crm/service-categories/${id}/`, data);
  return res.data;
};

export const deleteServiceCategory = async (id: number | string) => {
  const res = await api.delete(`/crm/service-categories/${id}/`);
  return res.data;
};

// --- Vendors ---
export async function fetchVendors(params?: ListParams) {
  return listPage<any>("/crm/vendors/", params);
}
export async function createVendor(payload: any) {
  const { data } = await api.post<any>("/crm/vendors/", payload);
  return data;
}
export async function updateVendor(id: number, payload: any) {
  const { data } = await api.patch<any>(`/crm/vendors/${id}/`, payload);
  return data;
}
export async function deleteVendor(id: number) {
  await api.delete(`/crm/vendors/${id}/`);
}
export async function getVendor(id: number) {
  const { data } = await api.get<any>(`/crm/vendors/${id}/`);
  return data;
}

// --- Purchase Orders ---
export async function fetchPurchaseOrders(params?: ListParams) {
  return listPage<any>("/crm/purchase-orders/", params);
}
export async function createPurchaseOrder(payload: any) {
  const { data } = await api.post<any>("/crm/purchase-orders/", payload);
  return data;
}
export async function updatePurchaseOrder(id: number, payload: any) {
  const { data } = await api.patch<any>(`/crm/purchase-orders/${id}/`, payload);
  return data;
}
export async function deletePurchaseOrder(id: number) {
  await api.delete(`/crm/purchase-orders/${id}/`);
}
export async function getPurchaseOrder(id: number) {
  const { data } = await api.get<any>(`/crm/purchase-orders/${id}/`);
  return data;
}
export async function updatePurchaseOrderStatus(id: number, status: string) {
  const { data } = await api.post<any>(`/crm/purchase-orders/${id}/change_status/`, { status });
  return data;
}

export async function convertPurchaseOrderToBill(id: number) {
  const { data } = await api.post<any>(`/crm/purchase-orders/${id}/convert_to_bill/`);
  return data;
}

export async function downloadPurchaseOrderPdf(id: number, poNumber: string) {
  const timestamp = new Date().getTime();
  const response = await api.get(`/crm/purchase-orders/${id}/pdf/?t=${timestamp}`, {
    responseType: "blob",
  });
  const blob = new Blob([response.data], { type: "application/pdf" });
  const url = window.URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.setAttribute("download", `PO_${poNumber}.pdf`);
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  window.URL.revokeObjectURL(url);
}

// Bills
export interface BillItem {
  id?: number;
  description: string;
  hsn_sac_code?: string;
  tax_category?: "" | "standard" | "zero" | "exempt";
  quantity: number;
  unit_price: number;
  tax_rate: number;
  total?: number;
}

export interface BillPayment {
  id: number;
  bill: number;
  amount: string | number;
  payment_date: string;
  payment_method: string;
  payment_method_display: string;
  transaction_id: string;
  receipt?: string | null;
  notes: string;
  created_by?: number | null;
  created_by_name?: string;
  created_at: string;
}

export interface Bill {
  id: number;
  bill_number: string;
  vendor: number;
  vendor_details?: {
    id: number;
    name: string;
    email?: string;
    phone?: string;
    address?: string;
    company_name?: string;
    tax_id?: string;
    payment_terms?: string;
    currency?: string;
  };
  purchase_order?: number | null;
  currency?: string | null;
  exchange_rate?: string | number;
  vendor_reference?: string;
  tax_regime?: "in_gst" | "ae_vat" | "generic";
  tax_regime_display?: string;
  vendor_tax_id?: string;
  reverse_charge?: boolean;
  reverse_charge_amount?: string | number;
  place_of_supply?: string;
  supply_type?: "intra" | "inter";
  supply_type_display?: string;
  purchase_order_details?: {
    id: number;
    po_number: string;
  } | null;
  bill_date: string;
  due_date: string | null;
  category: string;
  category_display?: string;
  payment_terms: string;
  attachment?: string | null;
  status: "draft" | "open" | "partial" | "paid" | "cancelled";
  status_display?: string;
  subtotal: string | number;
  discount_amount?: string | number;
  taxable_amount?: string | number;
  cgst_amount?: string | number;
  sgst_amount?: string | number;
  igst_amount?: string | number;
  tax_amount: string | number;
  round_off?: string | number;
  total_amount: string | number;
  tds_section?: string;
  tds_section_display?: string;
  tds_rate?: string | number;
  tds_amount?: string | number;
  net_payable?: string | number;
  amount_paid: string | number;
  amount_due: string | number;
  notes?: string;
  items: BillItem[];
  payments: BillPayment[];
  is_overdue?: boolean;
  days_overdue?: number;
  created_at?: string;
  updated_at?: string;
}

export interface BillKPIs {
  total_outstanding: number;
  overdue_amount: number;
  overdue_count: number;
  due_next_7_days: number;
  paid_this_month: number;
  counts: {
    all: number;
    draft: number;
    open: number;
    partial: number;
    paid: number;
    cancelled: number;
    overdue: number;
  };
}

export async function getBills(params?: any) {
  return listPage<Bill>("/crm/bills/", params);
}
export async function getBillKPIs() {
  const { data } = await api.get<BillKPIs>("/crm/bills/kpis/");
  return data;
}
export async function createBill(payload: FormData | any) {
  const headers = payload instanceof FormData ? { "Content-Type": "multipart/form-data" } : undefined;
  const { data } = await api.post<Bill>("/crm/bills/", payload, { headers });
  return data;
}
export async function updateBill(id: number, payload: FormData | any) {
  const headers = payload instanceof FormData ? { "Content-Type": "multipart/form-data" } : undefined;
  const { data } = await api.patch<Bill>(`/crm/bills/${id}/`, payload, { headers });
  return data;
}
export async function deleteBill(id: number) {
  await api.delete(`/crm/bills/${id}/`);
}
export async function getBill(id: number) {
  const { data } = await api.get<Bill>(`/crm/bills/${id}/`);
  return data;
}
export async function updateBillStatus(id: number, status: string) {
  const { data } = await api.post<any>(`/crm/bills/${id}/change_status/`, { status });
  return data;
}
export async function recordBillPayment(id: number, payload: FormData | Record<string, any>) {
  const headers = payload instanceof FormData ? { "Content-Type": "multipart/form-data" } : undefined;
  const { data } = await api.post<Bill>(`/crm/bills/${id}/record-payment/`, payload, { headers });
  return data;
}
export async function deleteBillPayment(billId: number, paymentId: number) {
  const { data } = await api.delete<Bill>(`/crm/bills/${billId}/payments/${paymentId}/`);
  return data;
}
export async function openBillPdfInNewTab(id: number) {
  const timestamp = new Date().getTime();
  const response = await api.get(`/crm/bills/${id}/pdf/?t=${timestamp}`, {
    responseType: "blob",
  });
  const blob = new Blob([response.data], { type: "application/pdf" });
  const url = window.URL.createObjectURL(blob);
  window.open(url, "_blank");
}

export async function downloadBillPdf(id: number, billNumber: string) {
  const timestamp = new Date().getTime();
  const response = await api.get(`/crm/bills/${id}/pdf/?t=${timestamp}`, {
    responseType: "blob",
  });
  const blob = new Blob([response.data], { type: "application/pdf" });
  const url = window.URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.setAttribute("download", `Bill_${billNumber}.pdf`);
  document.body.appendChild(link);
  link.click();
  setTimeout(() => {
    link.remove();
    window.URL.revokeObjectURL(url);
  }, 15000);
}


export async function getReportMonthlyMatrix(month: number, year: number) {
  const { data } = await api.get<DailyReportMatrixResponse>(`/attendance/reports/monthly-matrix/?month=${month}&year=${year}`);
  return data;
}

export async function getAIMonthlyAnalysis(month: number, year: number) {
  const { data } = await api.get<AIMonthlyPerformanceResponse>(`/attendance/reports/ai-monthly-analysis/?month=${month}&year=${year}`);
  return data;
}

export async function generateAIMonthlyAnalysis(month: number, year: number) {
  const { data } = await api.post<AIMonthlyPerformanceResponse>("/attendance/reports/ai-monthly-analysis/", { month, year });
  return data;
}

// Exchange rates (document currency -> company base currency)
export async function fetchExchangeRate(from: string, to?: string) {
  const { data } = await api.get<{ from: string; to: string; rate: string }>("/crm/fx-rate/", {
    params: to ? { from, to } : { from },
  });
  return data;
}
