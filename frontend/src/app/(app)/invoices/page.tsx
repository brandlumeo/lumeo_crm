"use client";

import { useEffect, useMemo, useState } from "react";
import { useInvoices, useCreateInvoice, useUpdateInvoice, useDeleteInvoice, useCustomerPage, useDealPage, useCurrentCompany, useAddInvoicePayment, useUpdateInvoicePayment, useDeleteInvoicePayment, useUnits, useInvoiceNumberAvailability } from "@/lib/queries";
import { downloadInvoicePdf, downloadReceiptPdf, fetchNextInvoiceNumber } from "@/lib/api";
import { FileText, Plus, Search, Loader2, Copy, Check, ExternalLink, Download, Trash2, DollarSign, Edit2, Receipt, CheckCircle2, Clock, AlertCircle, Wallet, X, Truck } from "lucide-react";
import Link from "next/link";
import { toast } from "sonner";
import { formatCurrency } from "@/lib/utils";
import { CurrencyPicker } from "@/components/currency-picker";
import { ShareButton } from "@/components/share-button";
import { DocTaxPanel, DocTaxTotals, LineTaxRate } from "@/components/tax-panel";
import {
  SALES_TAX_REGIMES,
  applyTaxPatch,
  computeDocTax,
  initialTaxSettings,
  lineTaxFields,
  normalizeTaxId,
  regimeForCurrency,
  taxPayload,
  taxSettingsFromDoc,
  type DocTaxSettings,
} from "@/lib/tax";

type InvoiceFilterTab = "all" | "pending" | "partially_paid" | "received" | "overdue" | "draft" | "void";

const PAYMENT_METHOD_OPTIONS = ["Bank Transfer", "UPI", "Cash", "Credit Card", "Cheque", "Other"];

function getInvoicePaymentMetrics(invoice: any) {
  const total = parseFloat(invoice.total || "0") || 0;
  const rawPaid = parseFloat(invoice.amount_paid || "0") || 0;
  const rawDue = parseFloat(invoice.amount_due ?? invoice.total ?? "0") || 0;

  if (invoice.status === "void") {
    return { total, received: 0, pending: 0, isOverdue: false, pct: 0 };
  }

  if (invoice.status === "paid" && rawPaid <= 0) {
    return { total, received: total, pending: 0, isOverdue: false, pct: total > 0 ? 100 : 0 };
  }

  const received = Math.max(rawPaid, 0);
  const pending = Math.max(rawDue, 0);
  const todayStr = new Date().toISOString().slice(0, 10);
  const isOverdue =
    invoice.status === "overdue" ||
    (Boolean(invoice.due_date) &&
      invoice.due_date < todayStr &&
      pending > 0 &&
      invoice.status !== "draft" &&
      invoice.status !== "paid");
  const pct = total > 0 ? Math.min(100, Math.round((received / total) * 100)) : 0;

  return { total, received, pending, isOverdue, pct };
}

export default function InvoicesPage() {
  const { data: company } = useCurrentCompany();
  const baseCurrency = (company?.currency || "INR").toUpperCase();
  const { data, isLoading } = useInvoices();
  const { data: customerData } = useCustomerPage({ page_size: 500 });
  const { data: dealData } = useDealPage({ page_size: 500 });
  
  const createMutation = useCreateInvoice();
  const deleteMutation = useDeleteInvoice();
  const updateMutation = useUpdateInvoice();
  const addPaymentMutation = useAddInvoicePayment();
  const updatePaymentMutation = useUpdateInvoicePayment();
  const deletePaymentMutation = useDeleteInvoicePayment();

  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editInvoiceId, setEditInvoiceId] = useState<number | null>(null);
  const [editingCustomerFallback, setEditingCustomerFallback] = useState<any | null>(null);
  const [editingDealFallback, setEditingDealFallback] = useState<any | null>(null);
  const localTodayIso = () => {
    const now = new Date();
    return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
  };

  const [newInvoice, setNewInvoice] = useState<{ invoice_number: string, currency?: string, exchange_rate: number, customer_id: number | null, deal_id: number | null, issue_date: string, payment_timing: "fixed" | "on_completion", due_date: string, notes: string, terms: string, items: { name: string, description?: string, quantity: number, unit_price: number | string, tax_rate: number, tax_category?: string, hsn_sac_code?: string, unit?: string }[] }>({ 
    invoice_number: "",
    currency: "", exchange_rate: 1,
    customer_id: null, 
    deal_id: null, 
    issue_date: localTodayIso(),
    payment_timing: "fixed",
    due_date: "",
    notes: "",
    terms: "",
    items: [{ name: "", description: "", quantity: 1, unit_price: 0, tax_rate: 0, unit: "" }]
  });
  const [taxSettings, setTaxSettings] = useState<DocTaxSettings>(() => initialTaxSettings(null));
  const taxCfg = SALES_TAX_REGIMES[taxSettings.tax_regime];
  const showHsn = taxSettings.taxApplicable && taxCfg.showHsn;
  const patchTax = (patch: Partial<DocTaxSettings>) => {
    const { settings, items } = applyTaxPatch(taxSettings, patch, newInvoice.items, company);
    setTaxSettings(settings);
    setNewInvoice((prev) => ({ ...prev, items }));
  };
  const [deleteInvoiceId, setDeleteInvoiceId] = useState<number | null>(null);
  const [copiedLink, setCopiedLink] = useState<string | null>(null);

  const [selectedInvoice, setSelectedInvoice] = useState<any>(null);
  const [isPaymentModalOpen, setIsPaymentModalOpen] = useState(false);
  const [newPayment, setNewPayment] = useState({ amount: 0, payment_date: localTodayIso(), payment_method: "Bank Transfer", transaction_id: "", notes: "" });
  const [editingPaymentId, setEditingPaymentId] = useState<number | null>(null);
  const [editingPayment, setEditingPayment] = useState({ amount: "", payment_date: "", payment_method: "Bank Transfer", transaction_id: "" });
  const [confirmDeletePaymentId, setConfirmDeletePaymentId] = useState<number | null>(null);
  const [statusFilter, setStatusFilter] = useState<InvoiceFilterTab>("all");
  const [searchQuery, setSearchQuery] = useState("");

  const invoices = data?.results || [];
  const customers = customerData?.results || [];
  const deals = dealData?.results || [];
  const invoiceNumberCheck = useInvoiceNumberAvailability(
    newInvoice.invoice_number,
    editInvoiceId,
    isModalOpen,
    invoices
  );
  const isInvoiceNumberMissing = Boolean(editInvoiceId && !newInvoice.invoice_number.trim());

  useEffect(() => {
    if (!isModalOpen || editInvoiceId) return;
    let cancelled = false;
    fetchNextInvoiceNumber()
      .then((nextNum) => {
        if (!cancelled && nextNum) {
          setNewInvoice((prev) =>
            prev.invoice_number.trim() ? prev : { ...prev, invoice_number: nextNum }
          );
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [isModalOpen, editInvoiceId]);

  const { kpis, counts, filteredInvoices } = useMemo(() => {
    let totalBilled = 0;
    let totalReceived = 0;
    let totalPending = 0;
    let totalOverdue = 0;
    let activeCount = 0;
    let pendingCount = 0;
    let partiallyPaidCount = 0;
    let receivedCount = 0;
    let overdueCount = 0;
    let draftCount = 0;
    let voidCount = 0;

    for (const inv of invoices) {
      const m = getInvoicePaymentMetrics(inv);
      const fx = parseFloat(String((inv as any).exchange_rate || "1")) || 1;

      if (inv.status === "void") {
        voidCount++;
      } else {
        activeCount++;
        totalBilled += m.total * fx;
        totalReceived += m.received * fx;
        totalPending += m.pending * fx;
        if (m.isOverdue) {
          totalOverdue += m.pending * fx;
          overdueCount++;
        }
        if (inv.status === "draft") {
          draftCount++;
        } else if (m.pending <= 0 || inv.status === "paid") {
          receivedCount++;
        } else {
          pendingCount++;
          if (inv.status === "partially_paid" || m.received > 0) {
            partiallyPaidCount++;
          }
        }
      }
    }

    const q = searchQuery.trim().toLowerCase();
    const filtered = invoices.filter((inv: any) => {
      const m = getInvoicePaymentMetrics(inv);
      if (statusFilter === "pending") {
        if (inv.status === "void" || inv.status === "draft" || inv.status === "paid" || m.pending <= 0) return false;
      } else if (statusFilter === "partially_paid") {
        if (inv.status !== "partially_paid" && !(m.received > 0 && m.pending > 0 && inv.status !== "void")) return false;
      } else if (statusFilter === "received") {
        if (inv.status === "void" || inv.status === "draft" || (inv.status !== "paid" && m.pending > 0)) return false;
      } else if (statusFilter === "overdue") {
        if (!m.isOverdue) return false;
      } else if (statusFilter === "draft") {
        if (inv.status !== "draft") return false;
      } else if (statusFilter === "void") {
        if (inv.status !== "void") return false;
      }

      if (!q) return true;
      return (
        (inv.invoice_number || "").toLowerCase().includes(q) ||
        (inv.customer_details?.name || "").toLowerCase().includes(q) ||
        (inv.customer_details?.company_name || "").toLowerCase().includes(q) ||
        (inv.deal_details?.title || "").toLowerCase().includes(q)
      );
    });

    const collectionRate = totalBilled > 0 ? Math.round((totalReceived / totalBilled) * 100) : 0;

    return {
      kpis: { totalBilled, totalReceived, totalPending, totalOverdue, collectionRate },
      counts: {
        all: invoices.length,
        active: activeCount,
        pending: pendingCount,
        partially_paid: partiallyPaidCount,
        received: receivedCount,
        overdue: overdueCount,
        draft: draftCount,
        void: voidCount,
      },
      filteredInvoices: filtered,
    };
  }, [invoices, statusFilter, searchQuery]);
  
  const { data: unitsData } = useUnits();
  const units = Array.isArray(unitsData) ? unitsData : (unitsData as any)?.results || [];

  const handleEditClick = (invoice: any) => {
    setEditInvoiceId(invoice.id);
    const resolvedCustomerId =
      invoice.customer_details?.id ??
      (typeof invoice.customer === "number" ? invoice.customer : invoice.customer?.id) ??
      null;
    const resolvedDealId =
      invoice.deal_details?.id ??
      (typeof invoice.deal === "number" ? invoice.deal : invoice.deal?.id) ??
      null;
    setEditingCustomerFallback(invoice.customer_details || null);
    setEditingDealFallback(invoice.deal_details || null);

    const combinedText = [
      invoice.terms || "",
      invoice.notes || "",
      ...(invoice.items || []).map((it: any) => it.description || ""),
    ].join(" ");
    const hasCompletionText = /\bon\s+completion\b/i.test(combinedText);
    setNewInvoice({
      invoice_number: invoice.invoice_number || "",
      currency: invoice.currency || baseCurrency,
      exchange_rate: parseFloat(invoice.exchange_rate || "1") || 1,
      customer_id: resolvedCustomerId,
      deal_id: resolvedDealId,
      issue_date: invoice.issue_date || "",
      payment_timing: !invoice.due_date && hasCompletionText ? "on_completion" : "fixed",
      due_date: invoice.due_date || "",
      notes: invoice.notes || "",
      terms: invoice.terms || "",
      items: invoice.items.map((item: any) => ({
        name: item.name,
        description: item.description,
        quantity: parseFloat(item.quantity),
        unit_price: parseFloat(item.unit_price),
        tax_rate: parseFloat(item.tax_rate),
        tax_category: item.tax_category || "",
        hsn_sac_code: item.hsn_sac_code || "",
        unit: item.unit
      }))
    });
    setTaxSettings(taxSettingsFromDoc(invoice, company));
    setIsModalOpen(true);
  };

  const handleCreate = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newInvoice.customer_id) return;
    if (invoiceNumberCheck.isDuplicate || invoiceNumberCheck.isChecking || isInvoiceNumberMissing) {
      if (invoiceNumberCheck.errorMessage) toast.error(invoiceNumberCheck.errorMessage);
      return;
    }
    
    // Filter out items without a name
    const validItems = newInvoice.items
      .filter(item => item.name.trim() !== "")
      .map(item => ({
        ...item,
        unit_price: Number.isFinite(Number(item.unit_price)) ? Number(item.unit_price) : 0,
        ...lineTaxFields(item, taxSettings),
        hsn_sac_code: item.hsn_sac_code || "",
      }));

    const currency = newInvoice.currency || baseCurrency;
    const payload: any = { customer: newInvoice.customer_id, items: validItems, currency, ...taxPayload(taxSettings) };
    if (currency !== baseCurrency && newInvoice.exchange_rate > 0 && newInvoice.exchange_rate !== 1) {
      payload.exchange_rate = newInvoice.exchange_rate;
    }
    if (newInvoice.deal_id) payload.deal = newInvoice.deal_id;
    if (newInvoice.issue_date) payload.issue_date = newInvoice.issue_date;
    const trimmedNumber = newInvoice.invoice_number.trim();
    const effectiveDueDate = newInvoice.payment_timing === "on_completion" ? null : (newInvoice.due_date || null);
    if (editInvoiceId) {
      payload.invoice_number = trimmedNumber;
      payload.due_date = effectiveDueDate;
      payload.notes = newInvoice.notes;
      payload.terms = newInvoice.terms;
    } else {
      if (trimmedNumber) payload.invoice_number = trimmedNumber;
      if (newInvoice.payment_timing === "on_completion") {
        payload.due_date = null;
      } else if (newInvoice.due_date) {
        payload.due_date = newInvoice.due_date;
      }
      if (newInvoice.notes.trim()) payload.notes = newInvoice.notes.trim();
      if (newInvoice.terms.trim()) payload.terms = newInvoice.terms.trim();
      else if (newInvoice.payment_timing === "on_completion") {
        payload.terms = "Balance payable on completion.";
      }
    }
    
    if (editInvoiceId) {
      updateMutation.mutate({ id: editInvoiceId, payload }, {
        onSuccess: () => {
          toast.success("Invoice updated.");
          setIsModalOpen(false);
          setEditInvoiceId(null);
          setEditingCustomerFallback(null);
          setEditingDealFallback(null);
          setNewInvoice({ invoice_number: "", currency: "", exchange_rate: 1, customer_id: null, deal_id: null, issue_date: localTodayIso(), payment_timing: "fixed", due_date: "", notes: "", terms: "", items: [{ name: "", description: "", quantity: 1, unit_price: 0, tax_rate: 0, unit: "" }] });
        },
        onError: (err: any) => {
          const data = err?.response?.data;
          const numErr = Array.isArray(data?.invoice_number) ? data.invoice_number[0] : data?.invoice_number;
          toast.error(numErr || data?.detail || "Failed to update invoice.");
        },
      });
    } else {
      createMutation.mutate(payload, {
        onSuccess: () => {
          toast.success("Invoice created.");
          setIsModalOpen(false);
          setNewInvoice({ invoice_number: "", currency: "", exchange_rate: 1, customer_id: null, deal_id: null, issue_date: localTodayIso(), payment_timing: "fixed", due_date: "", notes: "", terms: "", items: [{ name: "", description: "", quantity: 1, unit_price: 0, tax_rate: 0, unit: "" }] });
        },
        onError: (err: any) => {
          const data = err?.response?.data;
          const numErr = Array.isArray(data?.invoice_number) ? data.invoice_number[0] : data?.invoice_number;
          toast.error(numErr || data?.detail || "Failed to create invoice.");
        },
      });
    }
  };

  const handleStatusChange = (id: number, status: string) => {
    updateMutation.mutate(
      { id, payload: { status } },
      {
        onSuccess: () => toast.success(`Invoice status updated to ${status.replace("_", " ")}.`),
        onError: () => toast.error("Failed to update invoice status."),
      }
    );
  };

  const copyToClipboard = (token: string) => {
    const url = `${window.location.origin}/public/invoice/${token}`;
    navigator.clipboard.writeText(url);
    setCopiedLink(token);
    setTimeout(() => setCopiedLink(null), 2000);
  };

  const handleAddPayment = (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedInvoice || newPayment.amount <= 0) return;

    addPaymentMutation.mutate(
      { id: selectedInvoice.id, payload: newPayment },
      {
        onSuccess: (updatedInvoice) => {
          toast.success("Payment recorded and receipt generated.");
          setSelectedInvoice(updatedInvoice);
          const m = getInvoicePaymentMetrics(updatedInvoice);
          setNewPayment({ amount: m.pending > 0 ? m.pending : 0, payment_date: localTodayIso(), payment_method: "Bank Transfer", transaction_id: "", notes: "" });
        },
        onError: (err: any) => {
          toast.error(err?.response?.data?.error || err?.response?.data?.detail || "Failed to record payment.");
        },
      }
    );
  };

  const startEditingPayment = (payment: any) => {
    setConfirmDeletePaymentId(null);
    setEditingPaymentId(payment.id);
    setEditingPayment({
      amount: String(parseFloat(payment.amount || "0") || ""),
      payment_date: payment.payment_date || localTodayIso(),
      payment_method: payment.payment_method === "Check" ? "Cheque" : (payment.payment_method || "Bank Transfer"),
      transaction_id: payment.transaction_id || "",
    });
  };

  const handleSavePaymentEdit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedInvoice || editingPaymentId === null) return;
    const amt = parseFloat(editingPayment.amount);
    if (!Number.isFinite(amt) || amt <= 0) {
      toast.error("Amount must be greater than 0.");
      return;
    }
    updatePaymentMutation.mutate(
      {
        invoiceId: selectedInvoice.id,
        paymentId: editingPaymentId,
        payload: {
          amount: amt,
          payment_date: editingPayment.payment_date,
          payment_method: editingPayment.payment_method,
          transaction_id: editingPayment.transaction_id,
        },
      },
      {
        onSuccess: (updatedInvoice) => {
          toast.success("Payment updated.");
          setSelectedInvoice(updatedInvoice);
          setEditingPaymentId(null);
          const m = getInvoicePaymentMetrics(updatedInvoice);
          setNewPayment((prev) => ({ ...prev, amount: m.pending > 0 ? m.pending : 0 }));
        },
        onError: (err: any) => {
          toast.error(err?.response?.data?.error || err?.response?.data?.detail || "Failed to update payment.");
        },
      }
    );
  };

  const handleDeletePayment = (paymentId: number) => {
    if (!selectedInvoice) return;
    deletePaymentMutation.mutate(
      { invoiceId: selectedInvoice.id, paymentId },
      {
        onSuccess: (updatedInvoice) => {
          toast.success("Payment deleted.");
          setSelectedInvoice(updatedInvoice);
          setConfirmDeletePaymentId(null);
          if (editingPaymentId === paymentId) setEditingPaymentId(null);
          const m = getInvoicePaymentMetrics(updatedInvoice);
          setNewPayment((prev) => ({ ...prev, amount: m.pending > 0 ? m.pending : 0 }));
        },
        onError: (err: any) => {
          toast.error(err?.response?.data?.error || err?.response?.data?.detail || "Failed to delete payment.");
        },
      }
    );
  };

  const openPaymentModal = (invoice: any) => {
    const m = getInvoicePaymentMetrics(invoice);
    setSelectedInvoice(invoice);
    setEditingPaymentId(null);
    setConfirmDeletePaymentId(null);
    setNewPayment({ amount: m.pending > 0 ? m.pending : 0, payment_date: localTodayIso(), payment_method: "Bank Transfer", transaction_id: "", notes: "" });
    setIsPaymentModalOpen(true);
  };

  return (
    <>
      <div className="p-4 sm:p-6 md:p-8 w-full min-w-0 max-w-[1400px] mx-auto space-y-6 animate-fade-in">
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-2xl font-semibold text-ink">Invoices & Collections</h1>
          <p className="text-muted text-sm mt-1">Track billed totals, received payments, pending balances, and client receipts.</p>
        </div>
        <button
          onClick={() => {
            setEditInvoiceId(null);
            setEditingCustomerFallback(null);
            setEditingDealFallback(null);
            setNewInvoice({ invoice_number: "", currency: "", exchange_rate: 1, customer_id: null, deal_id: null, issue_date: localTodayIso(), payment_timing: "fixed", due_date: "", notes: "", terms: "", items: [{ name: "", description: "", quantity: 1, unit_price: 0, tax_rate: 0, unit: "" }] });
            setTaxSettings(initialTaxSettings(company));
            setIsModalOpen(true);
          }}
          className="bg-ink text-paper px-4 py-2 rounded-lg text-sm font-medium hover:opacity-90 transition-opacity flex items-center justify-center gap-2 shadow-sm w-full sm:w-auto shrink-0"
        >
          <Plus className="w-4 h-4" />
          New Invoice
        </button>
      </div>

      {/* ── Received & Pending KPI Summary Cards ────────────────────────────── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3.5 w-full min-w-0">
        <button
          type="button"
          onClick={() => setStatusFilter("all")}
          className={`text-left p-4 sm:p-5 rounded-xl border transition-all bg-paper shadow-2xs min-w-0 flex items-center gap-3.5 cursor-pointer ${
            statusFilter === "all" ? "border-ink/40 ring-1 ring-ink/10" : "border-line hover:border-ink/30"
          }`}
        >
          <div className="w-10 h-10 rounded-lg bg-bone border border-line flex items-center justify-center shrink-0">
            <Wallet className="w-5 h-5 text-ink" />
          </div>
          <div className="min-w-0">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-muted">Total Billed</div>
            <div className="text-xl font-bold text-ink tabular-nums truncate mt-0.5">
              {formatCurrency(kpis.totalBilled, baseCurrency)}
            </div>
            <div className="text-[11px] text-muted mt-0.5">{counts.active} active invoices</div>
          </div>
        </button>

        <button
          type="button"
          onClick={() => setStatusFilter("received")}
          className={`text-left p-4 sm:p-5 rounded-xl border transition-all bg-paper shadow-2xs min-w-0 flex items-center gap-3.5 cursor-pointer ${
            statusFilter === "received" ? "border-emerald-500 ring-1 ring-emerald-500/20" : "border-line hover:border-emerald-300"
          }`}
        >
          <div className="w-10 h-10 rounded-lg bg-emerald-50 border border-emerald-200 flex items-center justify-center shrink-0">
            <CheckCircle2 className="w-5 h-5 text-emerald-700" />
          </div>
          <div className="min-w-0">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-emerald-700">Received</div>
            <div className="text-xl font-bold text-emerald-700 tabular-nums truncate mt-0.5">
              {formatCurrency(kpis.totalReceived, baseCurrency)}
            </div>
            <div className="text-[11px] text-muted mt-0.5">{kpis.collectionRate}% collected • {counts.received} settled</div>
          </div>
        </button>

        <button
          type="button"
          onClick={() => setStatusFilter("pending")}
          className={`text-left p-4 sm:p-5 rounded-xl border transition-all bg-paper shadow-2xs min-w-0 flex items-center gap-3.5 cursor-pointer ${
            statusFilter === "pending" ? "border-amber-500 ring-1 ring-amber-500/20" : "border-line hover:border-amber-300"
          }`}
        >
          <div className="w-10 h-10 rounded-lg bg-amber-50 border border-amber-200 flex items-center justify-center shrink-0">
            <Clock className="w-5 h-5 text-amber-700" />
          </div>
          <div className="min-w-0">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-amber-700">Pending Balance</div>
            <div className="text-xl font-bold text-amber-700 tabular-nums truncate mt-0.5">
              {formatCurrency(kpis.totalPending, baseCurrency)}
            </div>
            <div className="text-[11px] text-muted mt-0.5">{counts.pending} awaiting payment</div>
          </div>
        </button>

        <button
          type="button"
          onClick={() => setStatusFilter("overdue")}
          className={`text-left p-4 sm:p-5 rounded-xl border transition-all bg-paper shadow-2xs min-w-0 flex items-center gap-3.5 cursor-pointer ${
            statusFilter === "overdue" ? "border-rose-500 ring-1 ring-rose-500/20" : "border-line hover:border-rose-300"
          }`}
        >
          <div className="w-10 h-10 rounded-lg bg-rose-50 border border-rose-200 flex items-center justify-center shrink-0">
            <AlertCircle className="w-5 h-5 text-rose-700" />
          </div>
          <div className="min-w-0">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-rose-700">Overdue</div>
            <div className="text-xl font-bold text-rose-700 tabular-nums truncate mt-0.5">
              {formatCurrency(kpis.totalOverdue, baseCurrency)}
            </div>
            <div className="text-[11px] text-muted mt-0.5">{counts.overdue} past due</div>
          </div>
        </button>
      </div>

      <div className="bg-paper border border-line rounded-xl overflow-hidden shadow-sm w-full min-w-0">
        <div className="p-4 border-b border-line flex flex-col lg:flex-row lg:items-center justify-between gap-3 bg-bone-2">
          <div className="flex items-center gap-1.5 flex-wrap">
            {(
              [
                { id: "all", label: "All", count: counts.all },
                { id: "pending", label: "Pending", count: counts.pending },
                { id: "partially_paid", label: "Partially Paid", count: counts.partially_paid },
                { id: "received", label: "Received", count: counts.received },
                { id: "overdue", label: "Overdue", count: counts.overdue },
                { id: "draft", label: "Draft", count: counts.draft },
                { id: "void", label: "Void", count: counts.void },
              ] as { id: InvoiceFilterTab; label: string; count: number }[]
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setStatusFilter(tab.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors flex items-center gap-1.5 cursor-pointer ${
                  statusFilter === tab.id
                    ? "bg-ink text-paper shadow-2xs"
                    : "bg-paper text-muted hover:text-ink border border-line"
                }`}
              >
                <span>{tab.label}</span>
                <span className={`text-[10px] px-1.5 py-0.2 rounded-full ${statusFilter === tab.id ? "bg-paper/20 text-paper" : "bg-bone-2 text-ink"}`}>
                  {tab.count}
                </span>
              </button>
            ))}
          </div>

          <div className="relative w-full lg:w-72 shrink-0">
            <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search invoice #, client, deal..."
              className="w-full pl-9 pr-8 py-2 bg-paper border border-line rounded-lg text-xs outline-none focus:border-ink transition-colors"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery("")}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-muted hover:text-ink"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>
        </div>

        {isLoading ? (
          <div className="p-12 flex justify-center">
            <Loader2 className="w-6 h-6 animate-spin text-muted" />
          </div>
        ) : filteredInvoices.length === 0 ? (
          <div className="p-12 flex flex-col items-center justify-center text-center">
            <div className="w-16 h-16 bg-bone rounded-full flex items-center justify-center mb-4 border border-line shadow-sm">
              <FileText className="w-8 h-8 text-muted" />
            </div>
            <h3 className="text-lg font-medium text-ink">
              {invoices.length === 0 ? "No invoices found" : "No matching invoices"}
            </h3>
            <p className="text-muted text-sm mt-1 mb-4 max-w-sm">
              {invoices.length === 0
                ? "Create your first invoice to get paid by your customers."
                : "Try clearing the search query or switching status filter tabs."}
            </p>
            {invoices.length > 0 && (
              <button
                type="button"
                onClick={() => {
                  setStatusFilter("all");
                  setSearchQuery("");
                }}
                className="px-3.5 py-1.5 text-xs font-medium rounded-lg border border-line bg-bone hover:bg-bone-2 text-ink"
              >
                Reset Filters
              </button>
            )}
          </div>
        ) : (
          <div className="overflow-x-auto w-full min-w-0">
            <table className="w-full min-w-[960px] text-left text-sm whitespace-nowrap">
              <thead className="bg-bone-2 border-b border-line text-[11px] uppercase tracking-wider text-muted">
                <tr>
                  <th className="px-5 py-3.5 font-semibold">Invoice</th>
                  <th className="px-5 py-3.5 font-semibold">Client</th>
                  <th className="px-5 py-3.5 font-semibold">Status</th>
                  <th className="px-5 py-3.5 font-semibold text-right">Total</th>
                  <th className="px-5 py-3.5 font-semibold text-right">Received</th>
                  <th className="px-5 py-3.5 font-semibold text-right">Pending</th>
                  <th className="px-5 py-3.5 font-semibold">Dates</th>
                  <th className="px-5 py-3.5 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {filteredInvoices.map((invoice: any) => {
                  const invCur = invoice.currency || company?.currency;
                  const metrics = getInvoicePaymentMetrics(invoice);
                  return (
                  <tr key={invoice.id} className="hover:bg-bone-2/40 transition-colors">
                    <td className="px-5 py-3.5">
                      <div className="font-semibold text-ink">{invoice.invoice_number}</div>
                      {invoice.deal_details?.title && (
                        <div className="text-xs text-muted truncate max-w-[180px]">{invoice.deal_details.title}</div>
                      )}
                    </td>
                    <td className="px-5 py-3.5">
                      <div className="font-medium text-ink truncate max-w-[190px]">
                        {invoice.customer_details?.name || "Unknown Client"}
                      </div>
                      {invoice.customer_details?.company_name && invoice.customer_details.company_name !== invoice.customer_details.name && (
                        <div className="text-xs text-muted truncate max-w-[190px]">{invoice.customer_details.company_name}</div>
                      )}
                    </td>
                    <td className="px-5 py-3.5">
                      <select
                        value={invoice.status}
                        onChange={(e) => handleStatusChange(invoice.id, e.target.value)}
                        className={`px-2.5 py-1 rounded-full text-xs font-medium capitalize outline-none transition-colors border cursor-pointer ${
                          invoice.status === "paid" ? "bg-emerald-100 text-emerald-800 border-emerald-200 focus:border-emerald-400" :
                          invoice.status === "partially_paid" ? "bg-amber-100 text-amber-800 border-amber-200 focus:border-amber-400" :
                          invoice.status === "sent" ? "bg-blue-100 text-blue-800 border-blue-200 focus:border-blue-400" :
                          invoice.status === "overdue" ? "bg-rose-100 text-rose-800 border-rose-200 focus:border-rose-400" :
                          invoice.status === "void" ? "bg-slate-200 text-slate-700 border-slate-300 focus:border-slate-400" :
                          "bg-slate-100 text-slate-800 border-slate-200 focus:border-slate-400"
                        }`}
                      >
                        <option value="draft">Draft</option>
                        <option value="sent">Sent</option>
                        <option value="partially_paid">Partially Paid</option>
                        <option value="paid">Paid</option>
                        <option value="overdue">Overdue</option>
                        <option value="void">Void</option>
                      </select>
                    </td>
                    <td className="px-5 py-3.5 text-right font-semibold text-ink tabular-nums">
                      <div>{formatCurrency(metrics.total, invCur)}</div>
                      {metrics.received > 0 && metrics.pending > 0 && (
                        <div className="w-20 h-1 bg-bone-2 rounded-full overflow-hidden ml-auto mt-1">
                          <div className="h-full bg-emerald-500 rounded-full" style={{ width: `${metrics.pct}%` }} />
                        </div>
                      )}
                    </td>
                    <td className="px-5 py-3.5 text-right font-medium tabular-nums">
                      {metrics.received > 0 ? (
                        <span className="text-emerald-700">{formatCurrency(metrics.received, invCur)}</span>
                      ) : (
                        <span className="text-muted">—</span>
                      )}
                    </td>
                    <td className="px-5 py-3.5 text-right font-semibold tabular-nums">
                      {invoice.status === "void" ? (
                        <span className="text-xs text-muted font-normal">Voided</span>
                      ) : metrics.pending > 0 ? (
                        <span className={metrics.isOverdue ? "text-rose-700" : "text-amber-700"}>
                          {formatCurrency(metrics.pending, invCur)}
                        </span>
                      ) : (
                        <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">
                          Settled
                        </span>
                      )}
                    </td>
                    <td className="px-5 py-3.5 text-xs">
                      <div className="text-ink">Issued: {invoice.issue_date}</div>
                      {invoice.due_date && (
                        <div className={metrics.isOverdue ? "text-rose-600 font-semibold mt-0.5" : "text-muted mt-0.5"}>
                          Due: {invoice.due_date}
                        </div>
                      )}
                    </td>
                    <td className="px-5 py-3.5 text-right">
                      <div className="flex items-center justify-end gap-1.5">
                        {invoice.status !== "void" && metrics.pending > 0 && (
                          <button
                            onClick={() => openPaymentModal(invoice)}
                            className="px-2.5 py-1.5 text-xs font-semibold text-emerald-700 bg-emerald-50 hover:bg-emerald-100 rounded-md transition-colors border border-emerald-200 flex items-center gap-1"
                            title="Record Received Payment"
                          >
                            <DollarSign className="w-3.5 h-3.5" />
                            <span>Receive</span>
                          </button>
                        )}
                        <button
                          onClick={() => openPaymentModal(invoice)}
                          className="p-2 text-ink hover:bg-bone-2 rounded-md transition-colors border border-line"
                          title="Payments & Receipts History"
                        >
                          <Receipt className="w-4 h-4" />
                        </button>
                        <button
                          onClick={() => handleEditClick(invoice)}
                          className="p-2 text-ink hover:bg-bone-2 rounded-md transition-colors border border-line"
                          title="Edit Invoice"
                        >
                          <Edit2 className="w-4 h-4" />
                        </button>
                        <button
                          onClick={() => setDeleteInvoiceId(invoice.id)}
                          className="p-2 text-red-600 hover:bg-red-50 rounded-md transition-colors border border-line"
                          title="Delete Invoice"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                        <ShareButton docType="invoice" docId={invoice.id} />
                        <Link
                          href={`/delivery-notes?source=invoice&id=${invoice.id}`}
                          className="p-2 text-ink hover:bg-bone-2 rounded-md transition-colors border border-line"
                          title="Create Delivery Note"
                        >
                          <Truck className="w-4 h-4" />
                        </Link>
                        <button
                          onClick={() => window.open(`/public/invoice/${invoice.public_token}?print=true`, '_blank')}
                          className="p-2 text-ink hover:bg-bone-2 rounded-md transition-colors border border-line"
                          title="Download PDF"
                        >
                          <Download className="w-4 h-4" />
                        </button>
                        <button
                          onClick={() => window.open(`/public/invoice/${invoice.public_token}`, '_blank')}
                          className="p-2 text-ink hover:bg-bone-2 rounded-md transition-colors border border-line"
                          title="Open Public Link"
                        >
                          <ExternalLink className="w-4 h-4" />
                        </button>
                        <button
                          onClick={() => copyToClipboard(invoice.public_token)}
                          className="flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-medium bg-bone-2 text-ink hover:bg-line rounded-md transition-colors"
                        >
                          {copiedLink === invoice.public_token ? (
                            <><Check className="w-3.5 h-3.5 text-emerald-600" /> Copied</>
                          ) : (
                            <><Copy className="w-3.5 h-3.5" /> Copy</>
                          )}
                        </button>
                      </div>
                    </td>
                  </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
      
      {isModalOpen && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center p-4 bg-black/40 backdrop-blur-sm animate-fade-in">
          <div className="bg-paper border border-line rounded-xl shadow-xl w-full max-w-2xl max-h-[90vh] overflow-hidden flex flex-col">
            <div className="p-5 border-b border-line flex justify-between items-center bg-bone">
              <h2 className="text-lg font-semibold text-ink">{editInvoiceId ? "Edit Invoice" : "New Invoice"}</h2>
              <button onClick={() => { setIsModalOpen(false); setEditInvoiceId(null); }} className="text-muted hover:text-ink text-xl font-light">&times;</button>
            </div>
            <form onSubmit={handleCreate} id="create-invoice-form" className="p-5 overflow-y-auto space-y-6">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="sm:col-span-2">
                  <label className="block text-sm font-medium text-ink mb-1.5">
                    Invoice Number {editInvoiceId ? "*" : "(Auto-loaded)"}
                  </label>
                  <div className="relative">
                    <input
                      type="text"
                      required={Boolean(editInvoiceId)}
                      maxLength={50}
                      placeholder={editInvoiceId ? "Enter invoice number" : "Auto-loaded next number"}
                      value={newInvoice.invoice_number}
                      onChange={(e) => setNewInvoice({ ...newInvoice, invoice_number: e.target.value })}
                      className={`w-full px-3 py-2 bg-bone border rounded-md text-sm font-mono outline-none transition-colors ${
                        invoiceNumberCheck.isDuplicate || isInvoiceNumberMissing
                          ? "border-rose-500 focus:border-rose-600 text-rose-700"
                          : "border-line focus:border-ink"
                      }`}
                    />
                    {invoiceNumberCheck.isChecking && (
                      <Loader2 className="w-4 h-4 animate-spin text-muted absolute right-3 top-1/2 -translate-y-1/2" />
                    )}
                  </div>
                  {invoiceNumberCheck.isDuplicate ? (
                    <p className="text-xs text-rose-600 mt-1 font-medium">{invoiceNumberCheck.errorMessage}</p>
                  ) : isInvoiceNumberMissing ? (
                    <p className="text-xs text-rose-600 mt-1 font-medium">Invoice number cannot be blank.</p>
                  ) : null}
                </div>

                <div>
                <label className="block text-sm font-medium text-ink mb-1.5">Customer *</label>
                <select
                  required
                  value={newInvoice.customer_id || ""}
                  onChange={(e) => {
                    const customerId = parseInt(e.target.value) || null;
                    const c: any = customers.find((x: any) => x.id === customerId);
                    const clientCurrency = (c?.currency || "").toUpperCase();
                    const currencyChanges = Boolean(clientCurrency) && clientCurrency !== (newInvoice.currency || baseCurrency);
                    setNewInvoice({
                      ...newInvoice,
                      customer_id: customerId,
                      ...(currencyChanges ? { currency: clientCurrency, exchange_rate: 1 } : {}),
                    });
                    const taxPatch: Partial<DocTaxSettings> = {};
                    if (currencyChanges) taxPatch.tax_regime = regimeForCurrency(clientCurrency, company);
                    if (c?.tax_id) taxPatch.customer_tax_id = normalizeTaxId(c.tax_id);
                    if (Object.keys(taxPatch).length) patchTax(taxPatch);
                  }}
                  className="w-full px-3 py-2 bg-bone border border-line rounded-md text-sm outline-none focus:border-ink transition-colors"
                >
                  <option value="">Select a customer</option>
                  {editingCustomerFallback && !customers.some((c: any) => c.id === editingCustomerFallback.id) && (
                    <option key={editingCustomerFallback.id} value={editingCustomerFallback.id}>
                      {editingCustomerFallback.name}
                    </option>
                  )}
                  {customers.map((c: any) => (
                    <option key={c.id} value={c.id}>{c.name}</option>
                  ))}
                </select>
              </div>
              
              <div>
                <label className="block text-sm font-medium text-ink mb-1.5">Deal (Optional)</label>
                <select
                  value={newInvoice.deal_id || ""}
                  onChange={(e) => setNewInvoice({ ...newInvoice, deal_id: parseInt(e.target.value) || null })}
                  className="w-full px-3 py-2 bg-bone border border-line rounded-md text-sm outline-none focus:border-ink transition-colors"
                >
                  <option value="">Select a deal</option>
                  {editingDealFallback && !deals.some((d: any) => d.id === editingDealFallback.id) && (
                    <option key={editingDealFallback.id} value={editingDealFallback.id}>
                      {editingDealFallback.title}
                    </option>
                  )}
                  {deals.map((d: any) => (
                    <option key={d.id} value={d.id}>{d.title}</option>
                  ))}
                </select>
              </div>
              
              <CurrencyPicker
                currency={newInvoice.currency || baseCurrency}
                rate={newInvoice.exchange_rate}
                baseCurrency={baseCurrency}
                onChange={(currency, exchange_rate) => {
                  const changed = currency !== (newInvoice.currency || baseCurrency);
                  setNewInvoice((prev) => ({ ...prev, currency, exchange_rate }));
                  if (changed) patchTax({ tax_regime: regimeForCurrency(currency, company) });
                }}
              />

              <div>
                <label className="block text-sm font-medium text-ink mb-1.5">Issue Date</label>
                <input
                  type="date"
                  value={newInvoice.issue_date}
                  onChange={(e) => setNewInvoice({ ...newInvoice, issue_date: e.target.value })}
                  className="w-full px-3 py-2 bg-bone border border-line rounded-md text-sm outline-none focus:border-ink transition-colors"
                />
              </div>

              <div className="sm:col-span-2">
                <label className="block text-sm font-medium text-ink mb-1.5">Payment Timing</label>
                <div className="grid grid-cols-2 gap-2 mb-2">
                  <button
                    type="button"
                    onClick={() => setNewInvoice({ ...newInvoice, payment_timing: "fixed" })}
                    className={`px-2.5 py-1.5 text-xs font-medium rounded-md border transition-colors ${
                      newInvoice.payment_timing === "fixed"
                        ? "bg-ink text-paper border-ink"
                        : "bg-bone text-ink border-line hover:bg-bone-2"
                    }`}
                  >
                    Fixed Due Date
                  </button>
                  <button
                    type="button"
                    onClick={() => setNewInvoice({ ...newInvoice, payment_timing: "on_completion", due_date: "" })}
                    className={`px-2.5 py-1.5 text-xs font-medium rounded-md border transition-colors ${
                      newInvoice.payment_timing === "on_completion"
                        ? "bg-ink text-paper border-ink"
                        : "bg-bone text-ink border-line hover:bg-bone-2"
                    }`}
                  >
                    On Completion
                  </button>
                </div>
                {newInvoice.payment_timing === "fixed" ? (
                  <div className="flex items-center gap-2">
                    <input
                      type="date"
                      value={newInvoice.due_date}
                      onChange={(e) => setNewInvoice({ ...newInvoice, due_date: e.target.value })}
                      className="w-full px-3 py-2 bg-bone border border-line rounded-md text-sm outline-none focus:border-ink transition-colors"
                    />
                    {newInvoice.due_date && (
                      <button
                        type="button"
                        onClick={() => setNewInvoice({ ...newInvoice, due_date: "" })}
                        className="px-2.5 py-2 text-xs text-muted hover:text-ink border border-line rounded-md bg-bone"
                        title="Clear due date"
                      >
                        Clear
                      </button>
                    )}
                  </div>
                ) : (
                  <p className="text-xs text-muted bg-bone border border-line rounded-md px-3 py-2">
                    No fixed calendar due date — invoice will display <strong className="text-ink">On completion</strong>.
                  </p>
                )}
              </div>

              </div>

              {(() => {
                const textBlob = [
                  newInvoice.terms,
                  newInvoice.notes,
                  ...newInvoice.items.map((it) => it.description || ""),
                ].join(" ");
                const hasTimingConflict =
                  newInvoice.payment_timing === "fixed" &&
                  Boolean(newInvoice.due_date) &&
                  /\bon\s+completion\b/i.test(textBlob);
                const hasApproxHalfText = /\b50%\s*advance\b/i.test(textBlob);
                if (!hasTimingConflict && !hasApproxHalfText) return null;
                return (
                  <div className="p-3 rounded-lg border border-amber-300 bg-amber-50 text-amber-900 text-xs space-y-1.5">
                    {hasApproxHalfText && (
                      <div>
                        Note: Check any <strong>&ldquo;50% advance&rdquo;</strong> wording against exact totals (use e.g. <em>&ldquo;Advance of ₹9,000 received&rdquo;</em> if not an exact 50% split).
                      </div>
                    )}
                    {hasTimingConflict && (
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span>
                          Wording says <strong>&ldquo;on completion&rdquo;</strong> while Due Date is <strong>{newInvoice.due_date}</strong>.
                        </span>
                        <button
                          type="button"
                          onClick={() => setNewInvoice({ ...newInvoice, payment_timing: "on_completion", due_date: "" })}
                          className="px-2 py-1 rounded bg-amber-900 text-white text-[11px] font-medium hover:opacity-90"
                        >
                          Use On Completion (Clear Date)
                        </button>
                      </div>
                    )}
                  </div>
                );
              })()}

              <DocTaxPanel value={taxSettings} onChange={patchTax} docLabel="invoice" />

              {/* Line Items */}
              <div>
                <div className="flex items-center justify-between mb-3">
                  <h3 className="text-sm font-medium text-ink">Line Items</h3>
                  <button
                    type="button"
                    onClick={() => {
                      const rate = taxSettings.taxApplicable ? taxCfg.defaultRate : 0;
                      setNewInvoice({ ...newInvoice, items: [...newInvoice.items, { name: "", description: "", quantity: 1, unit_price: 0, tax_rate: rate, tax_category: rate > 0 ? "standard" : "", unit: "" }] });
                    }}
                    className="text-xs font-medium text-ink bg-bone px-2 py-1 rounded-md border border-line hover:bg-bone-2 transition-colors flex items-center gap-1"
                  >
                    <Plus className="w-3 h-3" /> Add Item
                  </button>
                </div>
                
                <div className="space-y-3">
                  {newInvoice.items.map((item, index) => (
                    <div key={index} className="flex items-start gap-2 sm:gap-3 p-3 bg-bone-2 rounded-lg border border-line/50">
                      <div className="flex-1 space-y-3">
                        <input
                          required
                          type="text"
                          placeholder="Item name"
                          value={item.name}
                          onChange={(e) => {
                            const newItems = [...newInvoice.items];
                            newItems[index].name = e.target.value;
                            setNewInvoice({ ...newInvoice, items: newItems });
                          }}
                          className="w-full px-3 py-1.5 bg-bone border border-line rounded-md text-sm outline-none focus:border-ink transition-colors"
                        />
                        <textarea
                          rows={2}
                          placeholder="Item description (optional)"
                          value={item.description || ""}
                          onChange={(e) => {
                            const newItems = [...newInvoice.items];
                            newItems[index].description = e.target.value;
                            setNewInvoice({ ...newInvoice, items: newItems });
                          }}
                          className="w-full px-3 py-1.5 bg-bone border border-line rounded-md text-sm outline-none focus:border-ink transition-colors resize-y"
                        />
                        <div className="flex items-center gap-2 sm:gap-3">
                          <div className="w-20">
                            <input
                              required
                              type="number"
                              min="1"
                              placeholder="Qty"
                              value={item.quantity || ""}
                              onChange={(e) => {
                                const newItems = [...newInvoice.items];
                                newItems[index].quantity = parseInt(e.target.value) || 0;
                                setNewInvoice({ ...newInvoice, items: newItems });
                              }}
                              className="w-full px-3 py-1.5 bg-bone border border-line rounded-md text-sm outline-none focus:border-ink transition-colors"
                            />
                          </div>
                          <div className="w-24">
                            <select
                              value={item.unit || ""}
                              onChange={(e) => {
                                const newItems = [...newInvoice.items];
                                newItems[index].unit = e.target.value;
                                setNewInvoice({ ...newInvoice, items: newItems });
                              }}
                              className="w-full px-2 py-1.5 bg-bone border border-line rounded-md text-sm outline-none focus:border-ink transition-colors"
                            >
                              <option value="">None</option>
                              {units.map((u: any) => (
                                <option key={u.id} value={u.name}>{u.name}</option>
                              ))}
                            </select>
                          </div>
                          <div className="flex-1">
                            <input
                              required
                              type="number"
                              min="0"
                              step="0.01"
                              placeholder="Price"
                              value={item.unit_price}
                              onChange={(e) => {
                                const newItems = [...newInvoice.items];
                                const raw = e.target.value;
                                newItems[index].unit_price = raw === "" ? "" : raw;
                                setNewInvoice({ ...newInvoice, items: newItems });
                              }}
                              className="w-full px-3 py-1.5 bg-bone border border-line rounded-md text-sm outline-none focus:border-ink transition-colors"
                            />
                          </div>
                          {showHsn && (
                            <div className="w-28">
                              <input
                                type="text"
                                inputMode="numeric"
                                maxLength={8}
                                placeholder="HSN/SAC"
                                aria-label="HSN/SAC code"
                                value={item.hsn_sac_code || ""}
                                onChange={(e) => {
                                  const newItems = [...newInvoice.items];
                                  newItems[index] = { ...newItems[index], hsn_sac_code: e.target.value.replace(/\D/g, "") };
                                  setNewInvoice({ ...newInvoice, items: newItems });
                                }}
                                className="w-full px-2 py-1.5 bg-bone border border-line rounded-md text-sm font-mono outline-none focus:border-ink transition-colors"
                              />
                            </div>
                          )}
                          {taxSettings.taxApplicable && (
                            <div className="w-28">
                              <LineTaxRate
                                regime={taxSettings.tax_regime}
                                rate={item.tax_rate}
                                category={item.tax_category}
                                onChange={(rate, category) => {
                                  const newItems = [...newInvoice.items];
                                  newItems[index] = { ...newItems[index], tax_rate: rate, tax_category: category };
                                  setNewInvoice({ ...newInvoice, items: newItems });
                                }}
                                className="w-full px-2 py-1.5 bg-bone border border-line rounded-md text-sm outline-none focus:border-ink transition-colors"
                              />
                            </div>
                          )}
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => {
                          const newItems = newInvoice.items.filter((_, i) => i !== index);
                          setNewInvoice({ ...newInvoice, items: newItems });
                        }}
                        className="p-1.5 text-red-500 hover:bg-red-50 rounded-md transition-colors mt-1"
                        disabled={newInvoice.items.length === 1}
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2 border-t border-line/60">
                <div>
                  <label className="block text-xs font-medium text-ink mb-1.5">Service Period / Notes (Optional)</label>
                  <textarea
                    rows={2}
                    placeholder="e.g. Service period: 01 Dec 2026 – 31 Dec 2026"
                    value={newInvoice.notes}
                    onChange={(e) => setNewInvoice({ ...newInvoice, notes: e.target.value })}
                    className="w-full px-3 py-2 bg-bone border border-line rounded-md text-xs outline-none focus:border-ink transition-colors resize-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-ink mb-1.5">Terms & Conditions (Optional)</label>
                  <textarea
                    rows={2}
                    placeholder="e.g. Balance ₹8,999 payable on completion."
                    value={newInvoice.terms}
                    onChange={(e) => setNewInvoice({ ...newInvoice, terms: e.target.value })}
                    className="w-full px-3 py-2 bg-bone border border-line rounded-md text-xs outline-none focus:border-ink transition-colors resize-none"
                  />
                </div>
              </div>
            </form>
            <div className="p-5 border-t border-line bg-bone flex flex-col sm:flex-row justify-between sm:items-center gap-4 mt-auto">
              <DocTaxTotals
                className="min-w-[270px]"
                totals={computeDocTax(newInvoice.items, taxSettings)}
                settings={taxSettings}
                currency={newInvoice.currency || baseCurrency}
                onChange={patchTax}
              />
              <div className="flex gap-3">
                <button
                  type="button"
                  onClick={() => { setIsModalOpen(false); setEditInvoiceId(null); }}
                  className="px-4 py-2 text-sm font-medium text-ink hover:bg-bone-2 rounded-lg transition-colors"
                >
                  Cancel
                </button>
                <button
                  form="create-invoice-form"
                  type="submit"
                  disabled={
                    createMutation.isPending ||
                    updateMutation.isPending ||
                    !newInvoice.customer_id ||
                    invoiceNumberCheck.isDuplicate ||
                    invoiceNumberCheck.isChecking ||
                    isInvoiceNumberMissing
                  }
                  className="flex items-center justify-center min-w-[120px] px-4 py-2 bg-ink text-bone text-sm font-medium rounded-lg hover:bg-ink/90 transition-colors disabled:opacity-70 disabled:cursor-not-allowed"
                >
                  {createMutation.isPending || updateMutation.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : editInvoiceId ? "Update Invoice" : "Create Invoice"}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {deleteInvoiceId !== null && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-ink/50 backdrop-blur-sm animate-in fade-in duration-200">
          <div className="bg-paper border border-line rounded-xl shadow-xl w-full max-w-md overflow-hidden animate-in zoom-in-95 duration-200">
            <div className="p-6">
              <h2 className="text-lg font-semibold text-ink">Delete Invoice</h2>
              <p className="text-muted mt-2 text-sm">
                Are you sure you want to delete this invoice? This action cannot be undone and will remove the invoice from all records.
              </p>
            </div>
            <div className="p-4 border-t border-line bg-bone flex justify-end gap-3">
              <button
                type="button"
                onClick={() => setDeleteInvoiceId(null)}
                className="px-4 py-2 text-sm font-medium text-ink hover:bg-bone-2 rounded-md transition-colors"
                disabled={deleteMutation.isPending}
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => {
                  if (deleteInvoiceId !== null) {
                    deleteMutation.mutate(deleteInvoiceId, {
                      onSuccess: () => setDeleteInvoiceId(null),
                      onError: (err) => {
                        console.error("Delete failed:", err);
                        alert("Failed to delete invoice. Check console for details.");
                        setDeleteInvoiceId(null);
                      }
                    });
                  }
                }}
                disabled={deleteMutation.isPending}
                className="bg-red-600 text-white px-4 py-2 rounded-md text-sm font-medium hover:bg-red-700 transition-colors flex items-center gap-2 disabled:opacity-50"
              >
                {deleteMutation.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : "Delete Invoice"}
              </button>
            </div>
          </div>
        </div>
      )}

      {isPaymentModalOpen && selectedInvoice && (
        <div className="fixed inset-0 z-[70] flex items-center justify-center p-3 sm:p-4 bg-ink/50 backdrop-blur-sm animate-in fade-in duration-200">
          <div className="bg-paper border border-line rounded-xl shadow-xl w-full max-w-lg max-h-[92dvh] flex flex-col overflow-hidden animate-in zoom-in-95 duration-200">
            <div className="p-4 sm:p-6 border-b border-line flex justify-between items-center bg-bone shrink-0">
              <h2 className="text-base sm:text-lg font-semibold text-ink flex items-center gap-2 min-w-0 truncate">
                <Receipt className="w-5 h-5 text-muted shrink-0" />
                <span className="truncate">Payments for Invoice #{selectedInvoice.invoice_number}</span>
              </h2>
              <button onClick={() => setIsPaymentModalOpen(false)} className="text-muted hover:text-ink text-xl font-light shrink-0">&times;</button>
            </div>
            <div className="p-4 sm:p-6 flex-1 min-h-0 overflow-y-auto">
              {(() => {
                const modalMetrics = getInvoicePaymentMetrics(selectedInvoice);
                const cur = selectedInvoice.currency || company?.currency;
                return (
                  <>
              <div className="grid grid-cols-3 gap-4 mb-6">
                <div className="p-4 bg-bone border border-line rounded-lg text-center">
                  <div className="text-xs uppercase tracking-wider text-muted mb-1">Total</div>
                  <div className="font-semibold text-ink tabular-nums">{formatCurrency(modalMetrics.total, cur)}</div>
                </div>
                <div className="p-4 bg-emerald-50 border border-emerald-200 rounded-lg text-center">
                  <div className="text-xs uppercase tracking-wider text-emerald-700 mb-1">Received</div>
                  <div className="font-semibold text-emerald-700 tabular-nums">{formatCurrency(modalMetrics.received, cur)}</div>
                </div>
                <div className="p-4 bg-amber-50 border border-amber-200 rounded-lg text-center">
                  <div className="text-xs uppercase tracking-wider text-amber-700 mb-1">Pending</div>
                  <div className="font-semibold text-amber-700 tabular-nums">{formatCurrency(modalMetrics.pending, cur)}</div>
                </div>
              </div>

              {selectedInvoice.payments && selectedInvoice.payments.length > 0 && (
                <div className="mb-8">
                  <h3 className="text-sm font-medium text-ink mb-3">Payment History</h3>
                  <div className="space-y-3">
                    {selectedInvoice.payments.map((payment: any) => (
                      <div key={payment.id} className="p-3 bg-bone border border-line rounded-lg">
                        {editingPaymentId === payment.id ? (
                          <form onSubmit={handleSavePaymentEdit} className="space-y-3">
                            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                              <div>
                                <label className="block text-[11px] font-medium text-muted mb-1">Amount</label>
                                <input
                                  required
                                  type="number"
                                  step="0.01"
                                  min="0.01"
                                  value={editingPayment.amount}
                                  onChange={(e) => setEditingPayment({ ...editingPayment, amount: e.target.value })}
                                  className="w-full px-2.5 py-1.5 bg-paper border border-line rounded-md text-xs outline-none focus:border-ink"
                                />
                              </div>
                              <div>
                                <label className="block text-[11px] font-medium text-muted mb-1">Payment Date</label>
                                <input
                                  required
                                  type="date"
                                  value={editingPayment.payment_date}
                                  onChange={(e) => setEditingPayment({ ...editingPayment, payment_date: e.target.value })}
                                  className="w-full px-2.5 py-1.5 bg-paper border border-line rounded-md text-xs outline-none focus:border-ink"
                                />
                              </div>
                              <div>
                                <label className="block text-[11px] font-medium text-muted mb-1">Method</label>
                                <select
                                  required
                                  value={editingPayment.payment_method}
                                  onChange={(e) => setEditingPayment({ ...editingPayment, payment_method: e.target.value })}
                                  className="w-full px-2.5 py-1.5 bg-paper border border-line rounded-md text-xs outline-none focus:border-ink"
                                >
                                  {!PAYMENT_METHOD_OPTIONS.includes(editingPayment.payment_method) && (
                                    <option value={editingPayment.payment_method}>{editingPayment.payment_method}</option>
                                  )}
                                  {PAYMENT_METHOD_OPTIONS.map((opt) => (
                                    <option key={opt} value={opt}>{opt}</option>
                                  ))}
                                </select>
                              </div>
                            </div>
                            <div className="flex flex-col sm:flex-row gap-2 items-stretch sm:items-end">
                              <div className="flex-1">
                                <label className="block text-[11px] font-medium text-muted mb-1">Transaction ID / Reference</label>
                                <input
                                  type="text"
                                  placeholder="Optional"
                                  value={editingPayment.transaction_id}
                                  onChange={(e) => setEditingPayment({ ...editingPayment, transaction_id: e.target.value })}
                                  className="w-full px-2.5 py-1.5 bg-paper border border-line rounded-md text-xs outline-none focus:border-ink"
                                />
                              </div>
                              <div className="flex items-center gap-2 shrink-0">
                                <button
                                  type="button"
                                  onClick={() => setEditingPaymentId(null)}
                                  className="px-3 py-1.5 text-xs font-medium text-ink bg-paper border border-line rounded-md hover:bg-bone-2"
                                >
                                  Cancel
                                </button>
                                <button
                                  type="submit"
                                  disabled={updatePaymentMutation.isPending}
                                  className="px-3 py-1.5 text-xs font-medium bg-ink text-paper rounded-md hover:opacity-90 flex items-center gap-1.5 disabled:opacity-60"
                                >
                                  {updatePaymentMutation.isPending ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : "Save"}
                                </button>
                              </div>
                            </div>
                          </form>
                        ) : (
                          <div className="flex flex-wrap justify-between items-center gap-2">
                            <div className="min-w-0">
                              <div className="text-sm font-medium text-ink">
                                {payment.payment_method === "Check" ? "Cheque" : payment.payment_method}
                              </div>
                              <div className="text-xs text-muted mt-0.5">
                                {payment.payment_date} • {payment.receipt_number}
                                {payment.transaction_id ? ` • Ref: ${payment.transaction_id}` : ""}
                              </div>
                            </div>
                            <div className="flex items-center gap-2">
                              <div className="font-semibold text-emerald-600 tabular-nums mr-1">
                                {formatCurrency(parseFloat(payment.amount), cur)}
                              </div>
                              <button
                                type="button"
                                onClick={() => startEditingPayment(payment)}
                                className="p-1.5 text-ink hover:bg-bone-2 rounded-md transition-colors border border-line bg-paper"
                                title="Edit Payment"
                              >
                                <Edit2 className="w-3.5 h-3.5" />
                              </button>
                              {confirmDeletePaymentId === payment.id ? (
                                <div className="flex items-center gap-1">
                                  <button
                                    type="button"
                                    onClick={() => handleDeletePayment(payment.id)}
                                    disabled={deletePaymentMutation.isPending}
                                    className="px-2 py-1 text-[11px] font-medium bg-rose-600 text-white rounded-md hover:bg-rose-700 disabled:opacity-60"
                                  >
                                    {deletePaymentMutation.isPending ? "..." : "Delete"}
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => setConfirmDeletePaymentId(null)}
                                    className="px-2 py-1 text-[11px] font-medium bg-paper border border-line text-ink rounded-md hover:bg-bone-2"
                                  >
                                    Cancel
                                  </button>
                                </div>
                              ) : (
                                <button
                                  type="button"
                                  onClick={() => setConfirmDeletePaymentId(payment.id)}
                                  className="p-1.5 text-rose-600 hover:bg-rose-50 rounded-md transition-colors border border-line bg-paper"
                                  title="Delete Payment"
                                >
                                  <Trash2 className="w-3.5 h-3.5" />
                                </button>
                              )}
                              <button
                                type="button"
                                onClick={() => downloadReceiptPdf(selectedInvoice.id, payment.id, payment.receipt_number || "Receipt")}
                                className="p-1.5 text-ink hover:bg-bone-2 rounded-md transition-colors border border-line bg-paper"
                                title="Download Receipt"
                              >
                                <Download className="w-3.5 h-3.5" />
                              </button>
                              <ShareButton docType="receipt" docId={payment.id} label="Share receipt" className="p-1.5" />
                            </div>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {modalMetrics.pending > 0 && (
                <div>
                  <h3 className="text-sm font-medium text-ink mb-3 border-t border-line pt-6">Record Received Payment</h3>
                  <form onSubmit={handleAddPayment} className="space-y-4">
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                      <div>
                        <label className="block text-sm font-medium text-ink mb-1.5">Amount</label>
                        <input
                          required
                          type="number"
                          step="0.01"
                          min="0.01"
                          max={modalMetrics.pending}
                          value={newPayment.amount || ""}
                          onChange={(e) => setNewPayment({ ...newPayment, amount: parseFloat(e.target.value) || 0 })}
                          className="w-full px-3 py-2 bg-bone border border-line rounded-md text-sm outline-none focus:border-ink transition-colors"
                        />
                      </div>
                      <div>
                        <label className="block text-sm font-medium text-ink mb-1.5">Payment Date</label>
                        <input
                          required
                          type="date"
                          value={newPayment.payment_date}
                          onChange={(e) => setNewPayment({ ...newPayment, payment_date: e.target.value })}
                          className="w-full px-3 py-2 bg-bone border border-line rounded-md text-sm outline-none focus:border-ink transition-colors"
                        />
                      </div>
                      <div>
                        <label className="block text-sm font-medium text-ink mb-1.5">Payment Method</label>
                        <select
                          required
                          value={newPayment.payment_method}
                          onChange={(e) => setNewPayment({ ...newPayment, payment_method: e.target.value })}
                          className="w-full px-3 py-2 bg-bone border border-line rounded-md text-sm outline-none focus:border-ink transition-colors"
                        >
                          {PAYMENT_METHOD_OPTIONS.map((opt) => (
                            <option key={opt} value={opt}>{opt}</option>
                          ))}
                        </select>
                      </div>
                    </div>
                    <div>
                      <label className="block text-sm font-medium text-ink mb-1.5">Transaction ID / Reference (Optional)</label>
                      <input
                        type="text"
                        value={newPayment.transaction_id}
                        onChange={(e) => setNewPayment({ ...newPayment, transaction_id: e.target.value })}
                        className="w-full px-3 py-2 bg-bone border border-line rounded-md text-sm outline-none focus:border-ink transition-colors"
                      />
                    </div>
                    <button
                      type="submit"
                      disabled={addPaymentMutation.isPending}
                      className="w-full bg-ink text-paper px-4 py-2 rounded-lg text-sm font-medium hover:opacity-90 transition-opacity flex items-center justify-center gap-2"
                    >
                      {addPaymentMutation.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : "Record Payment"}
                    </button>
                  </form>
                </div>
              )}
                  </>
                );
              })()}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
