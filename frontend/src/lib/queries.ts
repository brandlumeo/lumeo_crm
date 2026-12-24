"use client";

import { useEffect, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";

import {
  fetchAllCustomers,
  fetchAllDeals,
  fetchAllLeads,
  fetchAllNotes,
  fetchAllTasks,
  fetchCrmCounts,
  fetchCurrentCompany,
  fetchCurrentSubscription,
  fetchCustomerPage,
  fetchDealPage,
  fetchLeadPage,
  fetchMe,
  fetchNotePage,
  fetchNotifications,
  fetchPlanCatalogue,
  fetchTaskPage,
  fetchUnreadCount,
  getAccessToken,
  fetchActivities,
  fetchLead,
  fetchProjects,
  fetchProject,
  createProject,
  updateProject,
  deleteProject,
  fetchTimesheets,
  fetchTimesheet,
  createTimesheet,
  updateTimesheet,
  deleteTimesheet,
  createLead,
  updateLead,
  deleteLead,
  scoreLead,
  importLeads,
  exportLeads,
  fetchDeal,
  fetchCustomer,
  fetchAttachments,
  fetchProducts,
  fetchCustomFields,
  fetchWorkflowRules,
  createSubscriptionCheckout,
  verifySubscription,
  reorderDeals,
  patchDeal,
  fetchPremiumAnalytics,
  fetchFinanceDashboard,
  fetchIncomes,
  createIncome,
  updateIncome,
  deleteIncome,
  Income,
  IncomeInput,
  fetchSMTPConfigs,
  createSMTPConfig,
  updateSMTPConfig,
  fetchEmailTemplates,
  createEmailTemplate,
  deleteEmailTemplate,
  fetchWebhookSubscriptions,
  createWebhookSubscription,
  deleteWebhookSubscription,
  testWebhookSubscription,
  fetchWebhookDeliveryLogs,
  sendEmail,
  fetchAttendanceStatus,
  punchIn,
  punchOut,
  startBreak,
  endBreak,
  fetchShiftHistory,
  fetchLeaves,
  submitLeave,
  reviewLeave,
  updateLeave,
  deleteLeave,
  fetchExpenses,
  submitExpense,
  reviewExpense,
  fetchAssets,
  createAsset,
  updateAsset,
  deleteAsset,
  fetchEmailAccounts,
  getOAuthUrl,
  handleOAuthCallback,
  deleteEmailAccount,
  fetchEmailMessages,
  fetchCalendarAccounts,
  connectCalendarAccount,
  deleteCalendarAccount,
  updateCalendarAccount,
  fetchBookingLinks,
  createBookingLink,
  updateBookingLink,
  deleteBookingLink,
  fetchCampaigns,
  createCampaign,
  updateCampaign,
  deleteCampaign,
  sendCampaign,
  sendTestCampaign,
  scheduleCampaign,
  fetchTickets,
  fetchTicket,
  createTicket,
  updateTicket,
  deleteTicket,
  createTicketComment,
  fetchTicketComments,
  fetchPublicBookingLink,
  submitPublicBooking,
  aiAssistantAction,
  inviteCustomerToPortal,
  fetchPublicQuote,
  signPublicQuote,
  fetchPublicInvoice,
  signPublicInvoice,
  payPublicInvoice,
  verifyPublicInvoicePayment,
  paypalPayPublicInvoice,
  verifyPaypalPublicInvoicePayment,
  getInvoiceSettings,
  updateInvoiceSettings,
  fetchExpenseClaims,
  ExpenseClaimFilters,
  createExpenseClaim,
  updateExpenseClaim,
  deleteExpenseClaim,
  approveExpenseClaim,
  fetchOfficeAssets,
  createOfficeAsset,
  updateOfficeAsset,
  deleteOfficeAsset,
  fetchQuotes,
  createQuote,
  updateQuote,
  deleteQuote,
  fetchQuoteTemplates,
  createQuoteTemplate,
  updateQuoteTemplate,
  deleteQuoteTemplate,
  fetchInvoices,
  checkInvoiceNumber,
  checkQuoteNumber,
  getInvoice,
  createInvoice,
  updateInvoice,
  deleteInvoice,
  addInvoicePayment,
  updateInvoicePayment,
  deleteInvoicePayment,
  type InvoicePaymentPayload,
  resetCustomerPassword,
  updateCompany,
  api,
  fetchOrders,
  createOrder,
  updateOrder,
  deleteOrder,
  fetchDeliveryNotes,
  createDeliveryNote,
  createDeliveryNoteFromSource,
  checkDeliveryNoteNumber,
  updateDeliveryNote,
  deleteDeliveryNote,
  fetchPublicDeliveryNote,
  signPublicDeliveryNote,
  fetchEvents,
  fetchCalendarEvents,
  createEvent,
  updateEvent,
  deleteEvent,
  sendDailyScheduleEmail,
  fetchNotices,
  createNotice,
  updateNotice,
  deleteNotice,
  fetchTeam,
  getReportMonthlyMatrix,
  getAIMonthlyAnalysis,
  generateAIMonthlyAnalysis,
} from "@/lib/api";
import type { ListParams, CampaignInput, TicketInput, TicketCommentInput, DailyReportMatrixResponse, AIMonthlyPerformanceResponse, QuoteTemplateInput } from "@/lib/types";

const fiveMinutes = 5 * 60 * 1000;

function authenticated() {
  // In a hybrid auth pattern (access token in sessionStorage, refresh token in HttpOnly cookie),
  // getAccessToken() is null when a user opens a new tab or returns after closing the browser.
  // If we return false here, useQuery stays in isPending:true forever and never attempts a fetch,
  // which prevents Axios interceptors from performing a silent token refresh or redirecting to /login.
  // Returning true ensures Axios fires, attempts silent refresh, and redirects to /login on failure.
  return typeof window !== "undefined";
}

export function useCurrentUser() {
  return useQuery({
    queryKey: ["me"],
    queryFn: fetchMe,
    staleTime: fiveMinutes,
    enabled: authenticated(),
  });
}

export function useCurrentCompany() {
  return useQuery({
    queryKey: ["company", "current"],
    queryFn: fetchCurrentCompany,
    staleTime: fiveMinutes,
    enabled: authenticated(),
  });
}

export function useCrmCounts() {
  return useQuery({
    queryKey: ["crm-counts"],
    queryFn: fetchCrmCounts,
    staleTime: 60 * 1000,
    enabled: authenticated(),
  });
}

export function useUpdateCompany() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: updateCompany,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["company"] });
    },
  });
}

export function useLeadPage(params: ListParams) {
  return useQuery({
    queryKey: ["crm", "leads", params],
    queryFn: () => fetchLeadPage(params),
    enabled: authenticated(),
    placeholderData: (previous) => previous,
  });
}

export function useCustomerPage(params: ListParams) {
  return useQuery({
    queryKey: ["crm", "customers", params],
    queryFn: () => fetchCustomerPage(params),
    enabled: authenticated(),
    placeholderData: (previous) => previous,
  });
}

export function useProjects(params?: Record<string, any>) {
  return useQuery({
    queryKey: ["crm", "projects", params],
    queryFn: () => fetchProjects(params),
    enabled: authenticated(),
    placeholderData: (previous) => previous,
  });
}

export function useProject(id: number) {
  return useQuery({
    queryKey: ["crm", "project", id],
    queryFn: () => fetchProject(id),
    enabled: authenticated() && !!id,
  });
}

export function useCreateProject() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createProject,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["crm", "projects"] }),
  });
}

export function useUpdateProject() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: updateProject,
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({ queryKey: ["crm", "projects"] });
      queryClient.invalidateQueries({ queryKey: ["crm", "project", variables.id] });
    },
  });
}

export function useDeleteProject() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: deleteProject,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["crm", "projects"] }),
  });
}

export function useDealPage(params: ListParams) {
  return useQuery({
    queryKey: ["crm", "deals", params],
    queryFn: () => fetchDealPage(params),
    enabled: authenticated(),
    placeholderData: (previous) => previous,
  });
}

export function useAllDealsBoard() {
  return useQuery({
    queryKey: ["deals-board"],
    queryFn: () => fetchAllDeals({ ordering: "row_order,-created_at" }),
    enabled: authenticated(),
    staleTime: 30 * 1000,
  });
}

export function useTaskPage(params: ListParams) {
  return useQuery({
    queryKey: ["crm", "tasks", params],
    queryFn: () => fetchTaskPage(params),
    enabled: authenticated(),
    placeholderData: (previous) => previous,
  });
}

export function useNotePage(params: ListParams) {
  return useQuery({
    queryKey: ["crm", "notes", params],
    queryFn: () => fetchNotePage(params),
    enabled: authenticated(),
    placeholderData: (previous) => previous,
  });
}

export function useActivities(params: ListParams) {
  return useQuery({
    queryKey: ["crm", "activities", params],
    queryFn: () => fetchActivities(params),
    enabled: authenticated(),
  });
}

export function useLead(id: number) {
  return useQuery({
    queryKey: ["crm", "leads", id],
    queryFn: () => fetchLead(id),
    enabled: authenticated() && !!id,
  });
}

export function useDeal(id: number) {
  return useQuery({
    queryKey: ["crm", "deals", id],
    queryFn: () => fetchDeal(id),
    enabled: authenticated() && !!id,
  });
}

export function useCustomer(id: number) {
  return useQuery({
    queryKey: ["crm", "customers", id],
    queryFn: () => fetchCustomer(id),
    enabled: authenticated() && !isNaN(id),
  });
}

export function useAttachments(params: ListParams) {
  return useQuery({
    queryKey: ["crm", "attachments", params],
    queryFn: () => fetchAttachments(params),
    enabled: authenticated(),
  });
}

export function useProductPage(params: ListParams) {
  return useQuery({
    queryKey: ["crm", "products", params],
    queryFn: () => fetchProducts(params),
    enabled: authenticated(),
  });
}

export function useResetCustomerPassword() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: resetCustomerPassword,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm", "customers"] });
    },
  });
}

export function useQuotePage(params: ListParams) {
  return useQuery({
    queryKey: ["crm", "quotes", params],
    queryFn: () => fetchQuotes(params),
    enabled: authenticated(),
  });
}

export function useInvoicePage(params: ListParams) {
  return useQuery({
    queryKey: ["crm", "invoices", params],
    queryFn: () => fetchInvoices(params),
    enabled: authenticated(),
  });
}




export function useDashboardBundle() {
  const queryClient = useQueryClient();
  return useQuery({
    queryKey: ["dashboard-bundle"],
    queryFn: async () => {
      const [me, company, leadsRes, customersRes, dealsRes, tasksRes, notesRes] = await Promise.all([
        fetchMe(),
        fetchCurrentCompany(),
        fetchLeadPage({ limit: 100 }),
        fetchCustomerPage({ limit: 100 }),
        fetchDealPage({ limit: 100 }),
        fetchTaskPage({ limit: 100 }),
        fetchNotePage({ limit: 100 }),
      ]);

      queryClient.setQueryData(["me"], me);
      queryClient.setQueryData(["company", "current"], company);

      return {
        me,
        company,
        leads: leadsRes.results,
        customers: customersRes.results,
        deals: dealsRes.results,
        tasks: tasksRes.results,
        notes: notesRes.results,
      };
    },
    staleTime: 60 * 1000,
    enabled: authenticated(),
  });
}

export function useCurrentSubscription() {
  return useQuery({
    queryKey: ["subscription", "current"],
    queryFn: fetchCurrentSubscription,
    staleTime: 5 * 60 * 1000,
    enabled: authenticated(),
  });
}

export function usePlanCatalogue() {
  return useQuery({
    queryKey: ["subscription", "plans"],
    queryFn: fetchPlanCatalogue,
    staleTime: 10 * 60 * 1000,
    enabled: authenticated(),
  });
}

export function useNotifications(params?: { unreadOnly?: boolean; date?: string; limit?: number; offset?: number }) {
  return useQuery({
    queryKey: ["notifications", params],
    queryFn: () => fetchNotifications(params),
    staleTime: 30 * 1000,
    refetchInterval: 60 * 1000,
    enabled: authenticated(),
  });
}

export function useUnreadCount() {
  return useQuery({
    queryKey: ["notifications", "unread-count"],
    queryFn: fetchUnreadCount,
    staleTime: 20 * 1000,
    refetchInterval: 30 * 1000, // Poll every 30s for bell badge
    enabled: authenticated(),
  });
}

export function useCustomFields(params?: ListParams) {
  return useQuery({
    queryKey: ["crm", "custom-fields", params],
    queryFn: () => fetchCustomFields(params),
    enabled: authenticated(),
  });
}

export function useWorkflowRules(params?: ListParams) {
  return useQuery({
    queryKey: ["crm", "workflow-rules", params],
    queryFn: () => fetchWorkflowRules(params),
    enabled: authenticated(),
  });
}

export function useCreateSubscriptionCheckout() {
  return useMutation({
    mutationFn: createSubscriptionCheckout,
  });
}

export function useVerifySubscription() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: verifySubscription,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["subscription"] });
      queryClient.invalidateQueries({ queryKey: ["company"] });
    },
  });
}

export function usePremiumAnalytics() {
  return useQuery({
    queryKey: ["premium-analytics"],
    queryFn: fetchPremiumAnalytics,
    staleTime: 60 * 1000,
    enabled: authenticated(),
  });
}
export function useFinanceDashboard(year?: number, month?: number, tx_scope?: string) {
  return useQuery({
    queryKey: ["finance-dashboard", year, month, tx_scope],
    queryFn: () => fetchFinanceDashboard({ year, month, tx_scope }),
    staleTime: 60 * 1000,
    enabled: authenticated(),
  });
}


export function useReorderDeals() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: reorderDeals,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm", "deals"] });
    },
  });
}

export function useSMTPConfigs() {
  return useQuery({
    queryKey: ["crm", "smtp-configs"],
    queryFn: fetchSMTPConfigs,
    enabled: authenticated(),
  });
}

export function useCreateSMTPConfig() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createSMTPConfig,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm", "smtp-configs"] });
    },
  });
}

export function useUpdateSMTPConfig() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: any }) => updateSMTPConfig(id, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm", "smtp-configs"] });
    },
  });
}

export function useEmailTemplates() {
  return useQuery({
    queryKey: ["crm", "email-templates"],
    queryFn: fetchEmailTemplates,
    enabled: authenticated(),
  });
}

export function useCreateEmailTemplate() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createEmailTemplate,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm", "email-templates"] });
    },
  });
}

export function useDeleteEmailTemplate() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: deleteEmailTemplate,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm", "email-templates"] });
    },
  });
}

export function useWebhookSubscriptions() {
  return useQuery({
    queryKey: ["crm", "webhook-subscriptions"],
    queryFn: fetchWebhookSubscriptions,
    enabled: authenticated(),
  });
}

export function useCreateWebhookSubscription() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createWebhookSubscription,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm", "webhook-subscriptions"] });
    },
  });
}

export function useDeleteWebhookSubscription() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: deleteWebhookSubscription,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm", "webhook-subscriptions"] });
    },
  });
}

export function useTestWebhookSubscription() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: testWebhookSubscription,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm", "webhook-delivery-logs"] });
    },
  });
}

export function useWebhookDeliveryLogs() {
  return useQuery({
    queryKey: ["crm", "webhook-delivery-logs"],
    queryFn: fetchWebhookDeliveryLogs,
    refetchInterval: 10000,
    enabled: authenticated(),
  });
}

export function useSendEmail() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: sendEmail,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm", "activities"] });
    },
  });
}

// ── Operational Hooks (Attendance, Leaves, Expenses, Assets) ──

export function useAttendanceStatus() {
  return useQuery({
    queryKey: ["attendance", "status"],
    queryFn: fetchAttendanceStatus,
    enabled: authenticated(),
    refetchInterval: 30000,
  });
}

export function usePunchIn() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: punchIn,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["attendance", "status"] });
      queryClient.invalidateQueries({ queryKey: ["attendance", "history"] });
    },
  });
}

export function usePunchOut() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: punchOut,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["attendance", "status"] });
      queryClient.invalidateQueries({ queryKey: ["attendance", "history"] });
    },
  });
}

export function useDeleteLead() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: deleteLead,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm", "leads"] });
      queryClient.invalidateQueries({ queryKey: ["crm-counts"] });
    },
  });
}

export function useScoreLead() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: scoreLead,
    onSuccess: (_, id) => {
      void queryClient.invalidateQueries({ queryKey: ["lead", id.toString()] });
      void queryClient.invalidateQueries({ queryKey: ["leads"] });
    },
  });
}

export function useImportLeads() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: importLeads,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["crm", "leads"] });
      void queryClient.invalidateQueries({ queryKey: ["crm-counts"] });
    },
  });
}

export function useStartBreak() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: startBreak,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["attendance", "status"] });
      queryClient.invalidateQueries({ queryKey: ["attendance", "history"] });
    },
  });
}

export function useEndBreak() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: endBreak,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["attendance", "status"] });
      queryClient.invalidateQueries({ queryKey: ["attendance", "history"] });
    },
  });
}

export function useShiftHistory(all: boolean = false) {
  return useQuery<any[]>({
    queryKey: ["attendance-history", all],
    queryFn: async () => {
      const res = await api.get(`/attendance/history/${all ? "?all=true" : ""}`);
      return res.data;
    },
  });
}

export function useAttendanceMatrix(month: number, year: number) {
  return useQuery({
    queryKey: ["attendance-matrix", month, year],
    queryFn: async () => {
      const { fetchAttendanceMatrix } = await import("./api");
      return fetchAttendanceMatrix(month, year);
    },
    enabled: !!month && !!year,
  });
}


export function useLeaves(all?: boolean, params?: { status?: string; leave_type?: string; search?: string }) {
  return useQuery({
    queryKey: ["attendance", "leaves", { all, ...params }],
    queryFn: () => fetchLeaves(all, params),
    enabled: authenticated(),
  });
}

export function useSubmitLeave() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: submitLeave,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["attendance", "leaves"] });
    },
  });
}

export function useApproveLeave() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: { status: "approved" | "rejected"; manager_notes?: string; pay_status?: "paid" | "unpaid" } }) =>
      reviewLeave(id, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["attendance", "leaves"] });
    },
  });
}

export function useUpdateLeave() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      payload,
    }: {
      id: string;
      payload: {
        leave_type?: "annual" | "paid" | "sick" | "casual" | "half_day" | "unpaid";
        start_date?: string;
        end_date?: string;
        reason?: string;
        attachment?: File | null;
      };
    }) => updateLeave(id, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["attendance", "leaves"] });
    },
  });
}

export function useDeleteLeave() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => deleteLeave(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["attendance", "leaves"] });
    },
  });
}

export function useExpenses(all?: boolean) {
  return useQuery({
    queryKey: ["attendance", "expenses", { all }],
    queryFn: () => fetchExpenses(all),
    enabled: authenticated(),
  });
}

export function useSubmitExpense() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: submitExpense,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["attendance", "expenses"] });
    },
  });
}

export function useApproveExpense() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: { status: "approved" | "rejected"; manager_notes?: string } }) =>
      reviewExpense(id, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["attendance", "expenses"] });
    },
  });
}

export function useAssets(params?: { unassigned?: boolean; assigned_to?: number }) {
  return useQuery({
    queryKey: ["attendance", "assets", params],
    queryFn: () => fetchAssets(params),
    enabled: authenticated(),
  });
}

export function useCreateAsset() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createAsset,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["attendance", "assets"] });
    },
  });
}

export function useUpdateAsset() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: {
      id: string;
      payload: {
        assigned_to?: number | null;
        condition?: "new" | "good" | "fair" | "damaged";
        name?: string;
        serial_number?: string;
        purchase_date?: string | null;
      };
    }) => updateAsset(id, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["attendance", "assets"] });
    },
  });
}

export function useDeleteAsset() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: deleteAsset,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["attendance", "assets"] });
    },
  });
}

export function useEmailAccounts(params?: ListParams) {
  return useQuery({
    queryKey: ["crm", "email-accounts", params],
    queryFn: () => fetchEmailAccounts(params),
    enabled: authenticated(),
  });
}

export function useGetOAuthUrl() {
  return useMutation({
    mutationFn: getOAuthUrl,
  });
}

export function useHandleOAuthCallback() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: handleOAuthCallback,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["crm", "email-accounts"] });
    },
  });
}

export function useDisconnectEmailAccount() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: deleteEmailAccount,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["emailAccounts"] });
    },
  });
}

export function useEmailMessages(params?: ListParams) {
  return useQuery({
    queryKey: ["crm", "email-messages", params],
    queryFn: () => fetchEmailMessages(params),
    enabled: authenticated(),
  });
}

export function useCalendarAccounts(params?: ListParams) {
  return useQuery({
    queryKey: ["crm", "calendar-accounts", params],
    queryFn: () => fetchCalendarAccounts(params),
    enabled: authenticated(),
  });
}

export function useConnectCalendarAccount() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: connectCalendarAccount,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm", "calendar-accounts"] });
    },
  });
}

export function useDeleteCalendarAccount() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: deleteCalendarAccount,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm", "calendar-accounts"] });
    },
  });
}

export function useUpdateCalendarAccount() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: any }) => updateCalendarAccount(id, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm", "calendar-accounts"] });
    },
  });
}

export function useBookingLinks(params?: ListParams) {
  return useQuery({
    queryKey: ["crm", "booking-links", params],
    queryFn: () => fetchBookingLinks(params),
    enabled: authenticated(),
  });
}

export function useCreateBookingLink() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createBookingLink,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm", "booking-links"] });
    },
  });
}

export function useUpdateBookingLink() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: any }) => updateBookingLink(id, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm", "booking-links"] });
    },
  });
}

export function useDeleteBookingLink() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: deleteBookingLink,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["bookingLinks"] });
    },
  });
}

export function useCampaigns(params?: ListParams) {
  return useQuery({
    queryKey: ["campaigns", params],
    queryFn: () => fetchCampaigns(params),
  });
}

export function useCreateCampaign() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createCampaign,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["campaigns"] });
    },
  });
}

export function useUpdateCampaign() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: Partial<CampaignInput> }) => updateCampaign(id, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["campaigns"] });
    },
  });
}

export function useDeleteCampaign() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: deleteCampaign,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["campaigns"] });
    },
  });
}


export function useSendCampaign() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: sendCampaign,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["campaigns"] });
    },
  });
}

export function useSendTestCampaign() {
  return useMutation({
    mutationFn: ({ id, email }: { id: number; email: string }) => sendTestCampaign(id, email),
  });
}

export function useScheduleCampaign() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, scheduled_at }: { id: number; scheduled_at: string }) => scheduleCampaign(id, scheduled_at),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["campaigns"] });
    },
  });
}

export function useTickets(params?: ListParams) {
  return useQuery({
    queryKey: ["tickets", params],
    queryFn: () => fetchTickets(params),
  });
}

export function useTicket(id: number) {
  return useQuery({
    queryKey: ["tickets", id],
    queryFn: () => fetchTicket(id),
    enabled: !!id,
  });
}

export function useCreateTicket() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createTicket,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["tickets"] });
    },
  });
}

export function useUpdateTicket() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: Partial<TicketInput> }) => updateTicket(id, payload),
    onSuccess: (_, { id }) => {
      void queryClient.invalidateQueries({ queryKey: ["tickets"] });
      void queryClient.invalidateQueries({ queryKey: ["tickets", id] });
    },
  });
}

export function useDeleteTicket() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: deleteTicket,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["tickets"] });
    },
  });
}

export function useCreateTicketComment() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ ticketId, payload }: { ticketId: number; payload: TicketCommentInput }) => createTicketComment(ticketId, payload),
    onSuccess: (_, { ticketId }) => {
      void queryClient.invalidateQueries({ queryKey: ["tickets", ticketId] });
      void queryClient.invalidateQueries({ queryKey: ["tickets"] });
    },
  });
}

export function useTicketComments(ticketId: number) {
  return useQuery({
    queryKey: ["tickets", ticketId, "comments"],
    queryFn: () => fetchTicketComments(ticketId),
    enabled: !!ticketId,
  });
}

export function usePublicQuote(token: string) {
  return useQuery({
    queryKey: ["public", "quote", token],
    queryFn: () => fetchPublicQuote(token),
    enabled: !!token,
  });
}

export function useSignPublicQuote() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ token, payload }: { token: string; payload: { signature_data: string; signed_by_name: string } }) => signPublicQuote(token, payload),
    onSuccess: (_, { token }) => {
      void queryClient.invalidateQueries({ queryKey: ["public", "quote", token] });
    },
  });
}

export function usePublicInvoice(token: string) {
  return useQuery({
    queryKey: ["public", "invoice", token],
    queryFn: () => fetchPublicInvoice(token),
    enabled: !!token,
  });
}

export function useSignPublicInvoice() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ token, payload }: { token: string; payload: { signature_data: string; signed_by_name: string } }) => signPublicInvoice(token, payload),
    onSuccess: (_, { token }) => {
      void queryClient.invalidateQueries({ queryKey: ["public", "invoice", token] });
    },
  });
}

export function usePayPublicInvoice() {
  return useMutation({
    mutationFn: ({ token }: { token: string }) => payPublicInvoice(token),
  });
}

export function useVerifyPublicInvoicePayment() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ token, payload }: { token: string; payload: { razorpay_payment_id: string; razorpay_order_id: string; razorpay_signature: string } }) => verifyPublicInvoicePayment(token, payload),
    onSuccess: (_, { token }) => {
      void queryClient.invalidateQueries({ queryKey: ["public", "invoice", token] });
    },
  });
}

export function usePaypalPayPublicInvoice() {
  return useMutation({
    mutationFn: ({ token, payload }: { token: string; payload: { return_url: string; cancel_url: string } }) => paypalPayPublicInvoice(token, payload),
  });
}

export function useVerifyPaypalPublicInvoicePayment() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ token, payload }: { token: string; payload: { paypal_order_id: string } }) => verifyPaypalPublicInvoicePayment(token, payload),
    onSuccess: (_, { token }) => {
      void queryClient.invalidateQueries({ queryKey: ["public", "invoice", token] });
    },
  });
}

// ── HR: Expenses ─────────────────────────────────────────────────────────────

export function useExpenseClaims(filters?: boolean | ExpenseClaimFilters) {
  return useQuery({
    queryKey: ["attendance", "expenses", filters],
    queryFn: () => fetchExpenseClaims(filters),
    enabled: authenticated(),
  });
}

export function useCreateExpenseClaim() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createExpenseClaim,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["attendance", "expenses"] });
      void queryClient.invalidateQueries({ queryKey: ["finance-dashboard"] });
    },
  });
}

export function useUpdateExpenseClaim() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: FormData | any }) =>
      updateExpenseClaim(id, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["attendance", "expenses"] });
      void queryClient.invalidateQueries({ queryKey: ["finance-dashboard"] });
    },
  });
}

export function useDeleteExpenseClaim() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => deleteExpenseClaim(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["attendance", "expenses"] });
      void queryClient.invalidateQueries({ queryKey: ["finance-dashboard"] });
    },
  });
}

export function useApproveExpenseClaim() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      payload,
    }: {
      id: string;
      payload: {
        status: "approved" | "rejected" | "settled";
        manager_notes?: string;
        settled_at?: string;
        settlement_reference?: string;
      };
    }) => approveExpenseClaim(id, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["attendance", "expenses"] });
      void queryClient.invalidateQueries({ queryKey: ["finance-dashboard"] });
    },
  });
}

// ── HR: Office Assets ────────────────────────────────────────────────────────

export function useOfficeAssets() {
  return useQuery({
    queryKey: ["attendance", "assets"],
    queryFn: fetchOfficeAssets,
    enabled: authenticated(),
  });
}

export function useCreateOfficeAsset() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createOfficeAsset,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["attendance", "assets"] });
    },
  });
}

export function useUpdateOfficeAsset() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: any }) => updateOfficeAsset(id, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["attendance", "assets"] });
    },
  });
}

export function useDeleteOfficeAsset() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: deleteOfficeAsset,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["attendance", "assets"] });
    },
  });
}

export function usePublicBookingLink(slug: string) {
  return useQuery({
    queryKey: ["public", "booking-link", slug],
    queryFn: () => fetchPublicBookingLink(slug),
    enabled: !!slug,
  });
}

export function useQuotes(params?: ListParams) {
  return useQuery({
    queryKey: ["quotes", params],
    queryFn: () => fetchQuotes(params),
  });
}

export function useCreateQuote() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createQuote,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["quotes"] });
    },
  });
}

export function useUpdateQuote() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: any }) => updateQuote(id, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["quotes"] });
    },
  });
}

export function useDeleteQuote() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: deleteQuote,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["quotes"] });
    },
  });
}

export function useQuoteTemplates(params?: ListParams) {
  return useQuery({
    queryKey: ["quote-templates", params],
    queryFn: () => fetchQuoteTemplates(params),
  });
}

export function useCreateQuoteTemplate() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createQuoteTemplate,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["quote-templates"] });
    },
  });
}

export function useUpdateQuoteTemplate() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: Partial<QuoteTemplateInput> }) =>
      updateQuoteTemplate(id, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["quote-templates"] });
    },
  });
}

export function useDeleteQuoteTemplate() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: deleteQuoteTemplate,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["quote-templates"] });
    },
  });
}

export function useInvoices(params?: ListParams) {
  return useQuery({
    queryKey: ["invoices", params],
    queryFn: () => fetchInvoices(params),
  });
}

export function useInvoice(id: number) {
  return useQuery({
    queryKey: ["invoice", id],
    queryFn: () => getInvoice(id),
    enabled: !!id,
  });
}

export function useCreateInvoice() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createInvoice,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["invoices"] });
    },
  });
}

export function useUpdateInvoice() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: any }) => updateInvoice(id, payload),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({ queryKey: ["invoices"] });
      void queryClient.invalidateQueries({ queryKey: ["invoice", variables.id] });
    },
  });
}

function useDocumentNumberAvailability(
  rawNumber: string,
  numberField: "invoice_number" | "quote_number",
  checkFn: (num: string, excludeId?: number | null) => Promise<{ available: boolean; detail: string }>,
  duplicateLabel: string,
  excludeId?: number | null,
  enabled = true,
  existingDocs: any[] = []
) {
  const trimmed = rawNumber.trim();
  const localMatch = Boolean(
    trimmed &&
      existingDocs.some(
        (doc) =>
          (doc?.[numberField] || "").trim().toLowerCase() === trimmed.toLowerCase() &&
          doc?.id !== excludeId
      )
  );

  const [remoteResult, setRemoteResult] = useState<{
    checkedValue: string;
    available: boolean;
    detail: string;
  } | null>(null);
  const [isChecking, setIsChecking] = useState(false);

  useEffect(() => {
    if (!enabled || !trimmed || localMatch) {
      setIsChecking(false);
      setRemoteResult(null);
      return;
    }

    let cancelled = false;
    setIsChecking(true);
    const timer = setTimeout(async () => {
      try {
        const res = await checkFn(trimmed, excludeId);
        if (!cancelled) {
          setRemoteResult({
            checkedValue: trimmed.toLowerCase(),
            available: res.available,
            detail: res.detail || "",
          });
        }
      } catch {
        if (!cancelled) setRemoteResult(null);
      } finally {
        if (!cancelled) setIsChecking(false);
      }
    }, 250);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [trimmed, excludeId, enabled, localMatch, checkFn]);

  const remoteDuplicate =
    Boolean(trimmed) &&
    remoteResult?.checkedValue === trimmed.toLowerCase() &&
    remoteResult.available === false;

  const isDuplicate = localMatch || remoteDuplicate;
  const errorMessage = isDuplicate
    ? remoteResult?.detail || `${duplicateLabel} '${trimmed}' already exists.`
    : "";

  return { isDuplicate, isChecking, errorMessage };
}

export function useInvoiceNumberAvailability(
  rawNumber: string,
  excludeId?: number | null,
  enabled = true,
  existingInvoices: any[] = []
) {
  return useDocumentNumberAvailability(
    rawNumber,
    "invoice_number",
    checkInvoiceNumber,
    "Invoice number",
    excludeId,
    enabled,
    existingInvoices
  );
}

export function useQuoteNumberAvailability(
  rawNumber: string,
  excludeId?: number | null,
  enabled = true,
  existingQuotes: any[] = []
) {
  return useDocumentNumberAvailability(
    rawNumber,
    "quote_number",
    checkQuoteNumber,
    "Quote number",
    excludeId,
    enabled,
    existingQuotes
  );
}

export function useDeleteInvoice() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: deleteInvoice,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["invoices"] });
    },
  });
}

export function useAddInvoicePayment() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: InvoicePaymentPayload }) => addInvoicePayment(id, payload),
    onSuccess: (_data, vars) => {
      queryClient.invalidateQueries({ queryKey: ["invoices"] });
      queryClient.invalidateQueries({ queryKey: ["invoice", vars.id] });
    },
  });
}

export function useUpdateInvoicePayment() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ invoiceId, paymentId, payload }: { invoiceId: number; paymentId: number; payload: Partial<InvoicePaymentPayload> }) =>
      updateInvoicePayment(invoiceId, paymentId, payload),
    onSuccess: (_data, vars) => {
      queryClient.invalidateQueries({ queryKey: ["invoices"] });
      queryClient.invalidateQueries({ queryKey: ["invoice", vars.invoiceId] });
    },
  });
}

export function useDeleteInvoicePayment() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ invoiceId, paymentId }: { invoiceId: number; paymentId: number }) =>
      deleteInvoicePayment(invoiceId, paymentId),
    onSuccess: (_data, vars) => {
      queryClient.invalidateQueries({ queryKey: ["invoices"] });
      queryClient.invalidateQueries({ queryKey: ["invoice", vars.invoiceId] });
    },
  });
}


export function useSubmitPublicBooking(slug: string) {
  return useMutation({
    mutationFn: (payload: { name: string; email: string; date: string; time: string }) => submitPublicBooking(slug, payload),
  });
}

export function useAIAssistant() {
  return useMutation({
    mutationFn: aiAssistantAction,
  });
}

// ----------------------------------------------------------------------
// Payroll API Hooks
// ----------------------------------------------------------------------
export function usePayroll(id: string) {
  return useQuery<any>({
    queryKey: ["payrolls", id],
    queryFn: async () => {
      const res = await api.get(`/attendance/payrolls/${id}/`);
      return res.data;
    },
    enabled: !!id,
  });
}

export function usePayrolls(all: boolean = false) {
  return useQuery<any[]>({
    queryKey: ["payrolls", all],
    queryFn: async () => {
      const res = await api.get(`/attendance/payrolls/${all ? "?all=true" : ""}`);
      return res.data;
    },
  });
}

export function useCreatePayroll() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: any) => {
      const res = await api.post("/attendance/payrolls/", payload);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["payrolls"] });
    },
  });
}

export function useUpdatePayroll() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, payload }: { id: string; payload: any }) => {
      const res = await api.put(`/attendance/payrolls/${id}/`, payload);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["payrolls"] });
    },
  });
}

export function useDeletePayroll() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      await api.delete(`/attendance/payrolls/${id}/`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["payrolls"] });
    },
  });
}

export interface BoardRecipient {
  id: string;
  name: string;
  email: string;
  role: string;
  designation: string;
  role_display: string;
  is_board: boolean;
  default_selected: boolean;
}

export function usePayrollBoardRecipients() {
  return useQuery<BoardRecipient[]>({
    queryKey: ["payroll-board-recipients"],
    queryFn: async () => {
      const res = await api.get("/attendance/payrolls/board-recipients/");
      return res.data;
    },
  });
}

export function useNotifyBoardPayroll() {
  return useMutation({
    mutationFn: async (payload: {
      month: number;
      year: number;
      recipient_emails: string[];
      custom_message?: string;
    }) => {
      const res = await api.post("/attendance/payrolls/notify-board/", payload);
      return res.data;
    },
  });
}

// ----------------------------------------------------------------------
// Holiday API Hooks
// ----------------------------------------------------------------------
export function useTeam() {
  return useQuery({
    queryKey: ["team"],
    queryFn: fetchTeam,
    // Keep the shared cache in the same shape as other fetchTeam consumers.
    // select transforms only this observer's result, not the cached response.
    select: (team) => team.users,
  });
}

export function useHolidays() {
  return useQuery<any[]>({
    queryKey: ["holidays"],
    queryFn: async () => {
      const res = await api.get("/attendance/holidays/");
      return res.data;
    },
  });
}

export function useCreateHoliday() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (payload: { name: string; date: string; description?: string }) => {
      const res = await api.post("/attendance/holidays/", payload);
      return res.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["holidays"] });
    },
  });
}

export function useDeleteHoliday() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      await api.delete(`/attendance/holidays/${id}/`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["holidays"] });
    },
  });
}

export function useInviteCustomerToPortal() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: inviteCustomerToPortal,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["crm", "customers"] });
    },
  });
}

// ── Orders ────────────────────────────────────────────────────────────────────

export function useOrders(params?: any) {
  return useQuery({
    queryKey: ["crm", "orders", params],
    queryFn: () => fetchOrders(params),
    enabled: authenticated(),
  });
}

export function useCreateOrder() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createOrder,
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ["crm", "orders"] }); },
  });
}

export function useUpdateOrder() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: any }) => updateOrder(id, payload),
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ["crm", "orders"] }); },
  });
}

export function useDeleteOrder() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: deleteOrder,
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ["crm", "orders"] }); },
  });
}

// ── Delivery Notes ────────────────────────────────────────────────────────────

export function useDeliveryNotes(params?: ListParams) {
  return useQuery({
    queryKey: ["crm", "delivery-notes", params],
    queryFn: () => fetchDeliveryNotes(params),
    enabled: authenticated(),
  });
}

export function useDeliveryNoteNumberAvailability(number: string, excludeId?: number | null) {
  const trimmed = number.trim();
  return useQuery({
    queryKey: ["crm", "delivery-note-number-check", trimmed, excludeId ?? null],
    queryFn: () => checkDeliveryNoteNumber(trimmed, excludeId),
    enabled: authenticated() && trimmed.length > 0,
    staleTime: 0,
  });
}

export function useCreateDeliveryNote() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createDeliveryNote,
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ["crm", "delivery-notes"] }); },
  });
}

export function useCreateDeliveryNoteFromSource() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createDeliveryNoteFromSource,
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ["crm", "delivery-notes"] }); },
  });
}

export function useUpdateDeliveryNote() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: import("@/lib/types").DeliveryNoteInput | Partial<import("@/lib/types").DeliveryNoteInput> }) =>
      updateDeliveryNote(id, payload),
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ["crm", "delivery-notes"] }); },
  });
}

export function useDeleteDeliveryNote() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: deleteDeliveryNote,
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ["crm", "delivery-notes"] }); },
  });
}

export function usePublicDeliveryNote(token: string) {
  return useQuery({
    queryKey: ["public", "delivery-note", token],
    queryFn: () => fetchPublicDeliveryNote(token),
    enabled: !!token,
  });
}

export function useSignPublicDeliveryNote() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ token, payload }: { token: string; payload: { receiver_signature: string; received_by_name: string } }) =>
      signPublicDeliveryNote(token, payload),
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({ queryKey: ["public", "delivery-note", variables.token] });
      queryClient.invalidateQueries({ queryKey: ["crm", "delivery-notes"] });
    },
  });
}

// ── Events ────────────────────────────────────────────────────────────────────

export function useEvents(params?: any) {
  return useQuery({
    queryKey: ["crm", "events", params],
    queryFn: () => fetchEvents(params),
    enabled: authenticated(),
  });
}

export function useCalendarEvents(year: number, month: number) {
  const range = {
    start_from: new Date(year, month, 1).toISOString(),
    start_before: new Date(year, month + 1, 1).toISOString(),
  };
  return useQuery({
    queryKey: ["crm", "events", "calendar", range],
    queryFn: () => fetchCalendarEvents(range),
    enabled: authenticated(),
  });
}

export function useCreateEvent() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createEvent,
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ["crm", "events"] }); },
  });
}

export function useUpdateEvent() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: any }) => updateEvent(id, payload),
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ["crm", "events"] }); },
  });
}

export function useDeleteEvent() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: deleteEvent,
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ["crm", "events"] }); },
  });
}

export function useSendDailyScheduleEmail() {
  return useMutation({
    mutationFn: sendDailyScheduleEmail,
  });
}

// ── Notices ───────────────────────────────────────────────────────────────────

export function useNotices(params?: any) {
  return useQuery({
    queryKey: ["crm", "notices", params],
    queryFn: () => fetchNotices(params),
    enabled: authenticated(),
  });
}

export function useCreateNotice() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createNotice,
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ["crm", "notices"] }); },
  });
}

export function useUpdateNotice() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: any }) => updateNotice(id, payload),
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ["crm", "notices"] }); },
  });
}

export function useDeleteNotice() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: deleteNotice,
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ["crm", "notices"] }); },
  });
}

// ── Products (Additional) ───────────────────────────────────────────────────

export function useUpdateProduct() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: any }) => import("./api").then(m => m.updateProduct(id, payload)),
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ["crm", "products"] }); },
  });
}

export function useDeleteProduct() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => import("./api").then(m => m.deleteProduct(id)),
    onSuccess: () => { 
      queryClient.invalidateQueries({ queryKey: ["crm", "products"] }); 
      queryClient.invalidateQueries({ queryKey: ["crm-counts"] });
    },
  });
}

// Invoice Settings hooks
export function useInvoiceSettings() {
  return useQuery({
    queryKey: ["invoiceSettings"],
    queryFn: getInvoiceSettings,
    staleTime: 5 * 60 * 1000,
  });
}

export function useUpdateInvoiceSettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: updateInvoiceSettings,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["invoiceSettings"] });
    },
  });
}

export function usePaymentMethods() { return useQuery({ queryKey: ['paymentMethods'], queryFn: () => import('./api').then(m => m.getPaymentMethods()) }); }
export function useCreatePaymentMethod() { const queryClient = useQueryClient(); return useMutation({ mutationFn: (data: any) => import('./api').then(m => m.createPaymentMethod(data)), onSuccess: () => { queryClient.invalidateQueries({ queryKey: ['paymentMethods'] }); } }); }
export function useUpdatePaymentMethod() { const queryClient = useQueryClient(); return useMutation({ mutationFn: (args: {id: number, data: any}) => import('./api').then(m => m.updatePaymentMethod(args)), onSuccess: () => { queryClient.invalidateQueries({ queryKey: ['paymentMethods'] }); } }); }
export function useDeletePaymentMethod() { const queryClient = useQueryClient(); return useMutation({ mutationFn: (id: number) => import('./api').then(m => m.deletePaymentMethod(id)), onSuccess: () => { queryClient.invalidateQueries({ queryKey: ['paymentMethods'] }); } }); }

// ── Units ───────────────────────────────────────────────────────────────────
export function useUnits() { 
  return useQuery({ 
    queryKey: ['units'], 
    queryFn: () => import('./api').then(m => m.fetchUnits()) 
  }); 
}
export function useCreateUnit() { 
  const queryClient = useQueryClient(); 
  return useMutation({ 
    mutationFn: (data: any) => import('./api').then(m => m.createUnit(data)), 
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ['units'] }); } 
  }); 
}
export function useUpdateUnit() { 
  const queryClient = useQueryClient(); 
  return useMutation({ 
    mutationFn: (args: {id: number, data: any}) => import('./api').then(m => m.updateUnit(args)), 
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ['units'] }); } 
  }); 
}
export function useDeleteUnit() { 
  const queryClient = useQueryClient(); 
  return useMutation({ 
    mutationFn: (id: string | number) => import('./api').then(m => m.deleteUnit(id)), 
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ['units'] }); } 
  }); 
}



// ── Timesheets ───────────────────────────────────────────────────────────────

export function useTimesheets(params?: Record<string, any>) {
  return useQuery({
    queryKey: ["timesheets", params],
    queryFn: () => fetchTimesheets(params),
  });
}

export function useTimesheet(id: number) {
  return useQuery({
    queryKey: ["timesheets", id],
    queryFn: () => fetchTimesheet(id),
    enabled: !!id,
  });
}

export function useCreateTimesheet() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: createTimesheet,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["timesheets"] }),
  });
}

export function useUpdateTimesheet() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: updateTimesheet,
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({ queryKey: ["timesheets"] });
      queryClient.invalidateQueries({ queryKey: ["timesheets", variables.id] });
    },
  });
}

export function useDeleteTimesheet() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: deleteTimesheet,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["timesheets"] }),
  });
}

import { 
  fetchVendors, 
  fetchPurchaseOrders, 
  convertPurchaseOrderToBill, 
  getBills, 
  getBillKPIs,
  recordBillPayment,
  deleteBillPayment,
  createBill, 
  updateBill, 
  deleteBill,
  type Bill,
  type BillItem,
  type BillPayment,
  type BillKPIs,
} from "@/lib/api";

export type { Bill, BillItem, BillPayment, BillKPIs };

export function useVendorPage(params: ListParams) {
  return useQuery({
    queryKey: ["crm", "vendors", params],
    queryFn: () => fetchVendors(params),
    staleTime: 1000 * 60,
  });
}

export function usePurchaseOrderPage(params: ListParams) {
  return useQuery({
    queryKey: ["crm", "purchase-orders", params],
    queryFn: () => fetchPurchaseOrders(params),
    staleTime: 1000 * 60,
  });
}

export function useConvertPurchaseOrderToBill() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => convertPurchaseOrderToBill(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["crm", "purchase-orders"] });
      void queryClient.invalidateQueries({ queryKey: ["bills"] });
    },
  });
}

// Bills
export function useBillPage(params: ListParams & { status?: string; vendor?: string | number; category?: string; search?: string }) {
  return useQuery({
    queryKey: ["bills", params],
    queryFn: () => getBills(params),
  });
}

export function useBillKPIs() {
  return useQuery<BillKPIs>({
    queryKey: ["bills", "kpis"],
    queryFn: () => getBillKPIs(),
    staleTime: 1000 * 30,
  });
}

export function useCreateBill() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: any) => createBill(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["bills"] });
    },
  });
}

export function useUpdateBill() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: number; data: any }) => updateBill(id, data),
    onSuccess: (_, { id }) => {
      queryClient.invalidateQueries({ queryKey: ["bills"] });
      queryClient.invalidateQueries({ queryKey: ["bill", id] });
    },
  });
}

export function useDeleteBill() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => deleteBill(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["bills"] });
    },
  });
}

export function useRecordBillPayment() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: FormData | Record<string, any> }) => recordBillPayment(id, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["bills"] });
      queryClient.invalidateQueries({ queryKey: ["finance-dashboard"] });
    },
  });
}

export function useDeleteBillPayment() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ billId, paymentId }: { billId: number; paymentId: number }) => deleteBillPayment(billId, paymentId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["bills"] });
      queryClient.invalidateQueries({ queryKey: ["finance-dashboard"] });
    },
  });
}


export function useReportMonthlyMatrix(month: number, year: number) {
  return useQuery<DailyReportMatrixResponse>({
    queryKey: ["daily-reports-matrix", month, year],
    queryFn: () => getReportMonthlyMatrix(month, year),
    enabled: authenticated(),
  });
}

export function useAIMonthlyAnalysis(month: number, year: number, enabled: boolean = true) {
  return useQuery<AIMonthlyPerformanceResponse>({
    queryKey: ["ai-monthly-performance", month, year],
    queryFn: () => getAIMonthlyAnalysis(month, year),
    enabled: authenticated() && enabled,
  });
}

export function useGenerateAIMonthlyAnalysis() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ month, year }: { month: number; year: number }) =>
      generateAIMonthlyAnalysis(month, year),
    onSuccess: (data, { month, year }) => {
      queryClient.setQueryData(["ai-monthly-performance", month, year], data);
      queryClient.invalidateQueries({ queryKey: ["ai-monthly-performance", month, year] });
    },
  });
}


export function useIncomes(params?: ListParams & { category?: string; payment_method?: string; year?: number; month?: number }) {
  return useQuery({
    queryKey: ["incomes", params],
    queryFn: () => fetchIncomes(params),
    staleTime: 30 * 1000,
    enabled: authenticated(),
  });
}

export function useCreateIncome() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: IncomeInput | FormData) => createIncome(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["incomes"] });
      queryClient.invalidateQueries({ queryKey: ["finance-dashboard"] });
    },
  });
}

export function useUpdateIncome() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: IncomeInput | FormData }) => updateIncome(id, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["incomes"] });
      queryClient.invalidateQueries({ queryKey: ["finance-dashboard"] });
    },
  });
}

export function useDeleteIncome() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => deleteIncome(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["incomes"] });
      queryClient.invalidateQueries({ queryKey: ["finance-dashboard"] });
    },
  });
}

export type { Income, IncomeInput };

