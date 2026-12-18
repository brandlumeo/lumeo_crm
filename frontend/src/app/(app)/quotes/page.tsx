"use client";

import Link from "next/link";
import { useState, useEffect, useMemo, Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { 
  useQuotes, useCreateQuote, useUpdateQuote, useDeleteQuote, 
  useCustomerPage, useDealPage, useLeadPage, useCurrentCompany, useUnits,
  useQuoteTemplates, useCreateQuoteTemplate, useDeleteQuoteTemplate,
  useQuoteNumberAvailability 
} from "@/lib/queries";
import { downloadQuotePdf, fetchNextQuoteNumber, openQuotePdfInNewTab } from "@/lib/api";
import { 
  FileText, Plus, Search, Loader2, Copy, Check, ExternalLink, Download, 
  Trash2, Edit2, Eye, Sparkles, Building2, User, Calendar, Clock, 
  Layers, DollarSign, ShieldAlert, CheckCircle2, ChevronRight, X,
  ChevronDown, BookmarkPlus, Star, Truck, Wallet, Send
} from "lucide-react";
import { EmptyState } from "@/components/empty-state";
import { SkeletonTable } from "@/components/skeleton-table";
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
import { toast } from "sonner";
import type { QuoteLineItem, QuoteTemplate } from "@/lib/types";

// Standard Agency Presets matching BrandLumeo's executive proposal format
const AGENCY_GROWTH_PRESET = {
  title: "Growth Package",
  duration: "1 Month",
  overview: "This quotation covers our Growth Package for client — a one-month digital marketing programme to build brand visibility and generate student enquiries through video content, social media management, Google Business Profile optimisation and Meta advertising.",
  items: [
    { item_number: "1", name: "Growth Package", description: "Comprehensive 1-month digital marketing & lead generation retainer", quantity: 1, unit_price: 15999, tax_rate: 0, unit: "Month", is_included: false },
    { item_number: "1.1", name: "Promotional Videos", description: "Concept, scripting, shooting and editing of short-form videos for Reels, Shorts and feeds", quantity: 4, unit_price: 0, tax_rate: 0, unit: "", is_included: true },
    { item_number: "1.2", name: "Trending Video", description: "Trend-based creative video using current formats to maximise reach", quantity: 1, unit_price: 0, tax_rate: 0, unit: "", is_included: true },
    { item_number: "1.3", name: "Social Media Management", description: "Content calendar, post design, captions, scheduling and page management (Instagram & Facebook)", quantity: 1, unit_price: 0, tax_rate: 0, unit: "Month", is_included: true },
    { item_number: "1.4", name: "Google Business Profile Optimisation", description: "Profile setup and audit, categories, keywords, photos, services and review strategy", quantity: 1, unit_price: 0, tax_rate: 0, unit: "", is_included: true },
    { item_number: "1.5", name: "Meta Ads Management", description: "Campaign strategy, targeting, ad creatives, setup, monitoring and optimisation", quantity: 1, unit_price: 0, tax_rate: 0, unit: "Month", is_included: true },
  ],
  payment_schedule: [
    { milestone: "50% Advance — on confirmation, to commence the project", amount: 8000 },
    { milestone: "50% Balance — on completion of the monthly scope", amount: 7999 }
  ],
  timeline: [
    { phase: "Week 1", description: "Onboarding, brand review, content calendar approval, Google Business Profile optimisation, Meta ads setup" },
    { phase: "Week 2-3", description: "Video production and publishing, trending video, regular posting, ad launch and optimisation" },
    { phase: "Week 4", description: "Remaining deliverables, campaign optimisation, performance report and recommendations" }
  ],
  client_responsibilities: [
    "Access to Instagram, Facebook, Meta Business Manager and Google Business Profile",
    "Logo, brand assets and course details",
    "Availability of premises and staff for video shoots",
    "Content approvals within 2 working days"
  ],
  exclusions: [
    "Meta ad spend (paid directly by the client to Meta)",
    "Website development, stock assets, influencer fees",
    "Work beyond the stated scope"
  ],
  terms_conditions: [
    "A 50% advance payment is required to commence the project; the balance is payable on completion.",
    "The client must provide all necessary account credentials and materials on time.",
    "Any work beyond the scope of this quotation will be charged additionally.",
    "Each deliverable includes up to two rounds of revisions.",
    "This quotation is valid for 15 days from the date of issue.",
    "Advertising and social media results depend on platform and market factors and are not guaranteed."
  ]
};

function QuotesPageContent() {
  const searchParams = useSearchParams();
  const leadParam = searchParams.get("lead_id");
  const createParam = searchParams.get("create");

  const { data: company } = useCurrentCompany();
  const baseCurrency = (company?.currency || "INR").toUpperCase();
  const { data, isLoading } = useQuotes();
  const { data: customerData } = useCustomerPage({ page_size: 500 });
  const { data: dealData } = useDealPage({ page_size: 500 });
  const { data: leadData } = useLeadPage({ page_size: 500 });
  
  const createMutation = useCreateQuote();
  const deleteMutation = useDeleteQuote();
  const updateMutation = useUpdateQuote();

  const { data: templateData } = useQuoteTemplates();
  const createTemplateMutation = useCreateQuoteTemplate();
  const deleteTemplateMutation = useDeleteQuoteTemplate();
  const templates: QuoteTemplate[] = templateData?.results || [];

  const [isModalOpen, setIsModalOpen] = useState(false);
  const [isTemplatesOpen, setIsTemplatesOpen] = useState(false);
  const [isSaveTemplateModalOpen, setIsSaveTemplateModalOpen] = useState(false);
  const [templateSaveName, setTemplateSaveName] = useState("");
  const [templateSaveDefault, setTemplateSaveDefault] = useState(false);

  const [activeTab, setActiveTab] = useState<"client" | "scope" | "terms" | "schedule">("client");
  const [editQuoteId, setEditQuoteId] = useState<number | null>(null);
  
  // Studio Form State
  const [clientType, setClientType] = useState<"lead" | "customer" | "custom">("lead");
  const [selectedLeadId, setSelectedLeadId] = useState<number | null>(null);
  const [selectedCustomerId, setSelectedCustomerId] = useState<number | null>(null);
  const [selectedDealId, setSelectedDealId] = useState<number | null>(null);
  
  const [clientName, setClientName] = useState("");
  const [clientAddress, setClientAddress] = useState("");
  const [clientPhone, setClientPhone] = useState("");
  const [quoteNumber, setQuoteNumber] = useState("");
  const [title, setTitle] = useState("");
  const [duration, setDuration] = useState("1 Month");
  const [validUntil, setValidUntil] = useState("");
  const [currency, setCurrency] = useState("INR");
  const [exchangeRate, setExchangeRate] = useState(1);
  const [overview, setOverview] = useState("");
  
  const [items, setItems] = useState<any[]>([
    { item_number: "1", name: "", description: "", quantity: 1, unit_price: 0, tax_rate: 0, unit: "", is_included: false }
  ]);
  const [taxSettings, setTaxSettings] = useState<DocTaxSettings>(() => initialTaxSettings(null));
  const taxCfg = SALES_TAX_REGIMES[taxSettings.tax_regime];
  const showHsn = taxSettings.taxApplicable && taxCfg.showHsn;
  const patchTax = (patch: Partial<DocTaxSettings>) => {
    const next = applyTaxPatch(taxSettings, patch, items, company);
    setTaxSettings(next.settings);
    setItems(next.items);
  };
  /** Template/preset rows arrive without tax; give billable rows the default rate when tax is on. */
  const withDefaultTax = (list: any[]) => {
    if (!taxSettings.taxApplicable) return list;
    const rate = taxCfg.defaultRate;
    return list.map((it) => (it.is_included ? it : { ...it, tax_rate: rate, tax_category: rate > 0 ? "standard" : "" }));
  };
  const [paymentSchedule, setPaymentSchedule] = useState<{ milestone: string; amount: number }[]>([]);
  const [timeline, setTimeline] = useState<{ phase: string; description: string }[]>([]);
  const [clientResponsibilities, setClientResponsibilities] = useState<string[]>([]);
  const [exclusions, setExclusions] = useState<string[]>([]);
  const [termsConditions, setTermsConditions] = useState<string[]>([]);

  const [deleteQuoteId, setDeleteQuoteId] = useState<number | null>(null);
  const [copiedLink, setCopiedLink] = useState<string | null>(null);
  const [pdfLoadingId, setPdfLoadingId] = useState<number | null>(null);
  const [statusFilter, setStatusFilter] = useState<"all" | "draft" | "sent" | "accepted" | "declined" | "expired">("all");
  const [searchQuery, setSearchQuery] = useState("");

  const quotes = data?.results || [];
  const customers = customerData?.results || [];
  const deals = dealData?.results || [];
  const leads = leadData?.results || [];

  // Line item totals (subtotal, GST/VAT split, total)
  const quoteTotals = useMemo(() => computeDocTax(items, taxSettings), [items, taxSettings]);
  const computedSubtotal = quoteTotals.total;

  // Auto split 50/50 payment helper
  const applyAutoPaymentSplit = () => {
    const total = computedSubtotal;
    const half1 = Math.round(total * 0.5);
    const half2 = total - half1;
    const isExactHalf = Math.abs(half1 - half2) < 0.01;
    setPaymentSchedule([
      {
        milestone: isExactHalf
          ? "50% Advance — on confirmation, to commence the project"
          : "Advance — on confirmation, to commence the project",
        amount: half1,
      },
      {
        milestone: isExactHalf
          ? "50% Balance — on completion of the monthly scope"
          : "Balance — on completion of the monthly scope",
        amount: half2,
      },
    ]);
    toast.success(isExactHalf ? "Applied 50% Advance / 50% Balance payment split" : "Applied Advance / Balance payment split");
  };

  const isBrandLumeo = (company?.name || "").toLowerCase().includes("brandlumeo");

  // Apply a dynamic QuoteTemplate
  const applyTemplate = (t: QuoteTemplate) => {
    setTitle(t.title || t.name);
    if (t.duration) setDuration(t.duration);
    const cName = clientName.trim() || "the client";
    if (t.overview) {
      setOverview(t.overview.replace(/client/gi, (match) => match === "Client" ? cName : cName.toLowerCase()));
    }
    if (t.items && t.items.length > 0) {
      setItems(withDefaultTax(JSON.parse(JSON.stringify(t.items))));
    }
    if (t.payment_schedule && t.payment_schedule.length > 0) {
      setPaymentSchedule(JSON.parse(JSON.stringify(t.payment_schedule)));
    }
    if (t.timeline && t.timeline.length > 0) {
      setTimeline(JSON.parse(JSON.stringify(t.timeline)));
    }
    if (t.client_responsibilities && t.client_responsibilities.length > 0) {
      setClientResponsibilities([...t.client_responsibilities]);
    }
    if (t.exclusions && t.exclusions.length > 0) {
      setExclusions([...t.exclusions]);
    }
    if (t.terms_conditions && t.terms_conditions.length > 0) {
      setTermsConditions([...t.terms_conditions]);
    }
    setIsTemplatesOpen(false);
    toast.success(`Loaded template "${t.name}"`);
  };

  // Fallback Preset
  const handleLoadPreset = () => {
    setTitle(AGENCY_GROWTH_PRESET.title);
    setDuration(AGENCY_GROWTH_PRESET.duration);
    const cName = clientName.trim() || "the client";
    setOverview(AGENCY_GROWTH_PRESET.overview.replace("client", cName));
    setItems(withDefaultTax(JSON.parse(JSON.stringify(AGENCY_GROWTH_PRESET.items))));
    setPaymentSchedule(JSON.parse(JSON.stringify(AGENCY_GROWTH_PRESET.payment_schedule)));
    setTimeline(JSON.parse(JSON.stringify(AGENCY_GROWTH_PRESET.timeline)));
    setClientResponsibilities([...AGENCY_GROWTH_PRESET.client_responsibilities]);
    setExclusions([...AGENCY_GROWTH_PRESET.exclusions]);
    setTermsConditions([...AGENCY_GROWTH_PRESET.terms_conditions]);
    toast.success(isBrandLumeo ? "Loaded BrandLumeo Growth Package SOW Preset" : "Loaded Sample Agency Proposal Template");
  };

  // Save current quote deliverables as reusable company template
  const handleSaveCurrentAsTemplate = async () => {
    if (!templateSaveName.trim()) {
      toast.error("Please enter a template name");
      return;
    }
    try {
      await createTemplateMutation.mutateAsync({
        name: templateSaveName.trim(),
        title: title || templateSaveName.trim(),
        duration,
        overview,
        items,
        payment_schedule: paymentSchedule,
        timeline,
        client_responsibilities: clientResponsibilities,
        exclusions,
        terms_conditions: termsConditions,
        is_default: templateSaveDefault,
      });
      toast.success(`Saved template "${templateSaveName.trim()}"`);
      setIsSaveTemplateModalOpen(false);
      setTemplateSaveName("");
      setTemplateSaveDefault(false);
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || "Failed to save template");
    }
  };

  // Delete a saved template
  const handleDeleteTemplate = async (e: React.MouseEvent, id: string, name: string) => {
    e.stopPropagation();
    if (!confirm(`Are you sure you want to delete template "${name}"?`)) return;
    try {
      await deleteTemplateMutation.mutateAsync(id);
      toast.success(`Deleted template "${name}"`);
    } catch (err: any) {
      toast.error("Failed to delete template");
    }
  };

  // Handle URL params for direct lead quotation creation
  useEffect(() => {
    if (leadParam && leads.length > 0) {
      const l = leads.find((x: any) => String(x.id) === String(leadParam));
      if (l) {
        setClientType("lead");
        setSelectedLeadId(l.id);
        setClientName(l.name || (l as any).company || "");
        setClientPhone(l.mobile || "");
        setClientAddress((l as any).address || "");

        if (createParam === "true") {
          const defaultTpl = templates.find((t) => t.is_default);
          if (defaultTpl) {
            applyTemplate(defaultTpl);
            setTitle(defaultTpl.title ? `${defaultTpl.title} - ${l.name}` : `Quotation - ${l.name}`);
          } else if (isBrandLumeo) {
            handleLoadPreset();
            setTitle(`Growth Package - ${l.name}`);
          } else {
            resetForm();
            setClientType("lead");
            setSelectedLeadId(l.id);
            setClientName(l.name || (l as any).company || "");
            setClientPhone(l.mobile || "");
            setClientAddress((l as any).address || "");
            setTitle(`Quotation - ${l.name}`);
          }
          setIsModalOpen(true);
        }
      }
    }
  }, [leadParam, leads, createParam, company, isBrandLumeo, templates]);

  // When Lead is selected
  const handleLeadSelect = (idStr: string) => {
    const id = parseInt(idStr, 10) || null;
    setSelectedLeadId(id);
    if (!id) return;
    const l = leads.find((x: any) => x.id === id);
    if (l) {
      setClientName(l.name || (l as any).company || "");
      setClientPhone(l.mobile || "");
      setClientAddress((l as any).address || "");
      if (!title) setTitle(`Quotation - ${l.name}`);
    }
  };

  // When Customer is selected
  const handleCustomerSelect = (idStr: string) => {
    const id = parseInt(idStr, 10) || null;
    setSelectedCustomerId(id);
    if (!id) return;
    const c = customers.find((x: any) => x.id === id) as any;
    if (c) {
      const taxPatch: Partial<DocTaxSettings> = {};
      if (c.currency && c.currency !== currency) {
        setCurrency(c.currency);
        setExchangeRate(1);
        taxPatch.tax_regime = regimeForCurrency(c.currency, company);
      }
      if (c.tax_id) taxPatch.customer_tax_id = normalizeTaxId(c.tax_id);
      if (Object.keys(taxPatch).length) patchTax(taxPatch);
      setClientName(c.name || c.company_name || "");
      setClientPhone(c.phone || "");
      setClientAddress(c.address || c.custom_data?.address || "");
      if (!title) setTitle(`Quotation - ${c.name}`);
    }
  };

  // Reset form
  const resetForm = () => {
    setEditQuoteId(null);
    setClientType("lead");
    setSelectedLeadId(null);
    setSelectedCustomerId(null);
    setSelectedDealId(null);
    setClientName("");
    setClientAddress("");
    setClientPhone("");
    setQuoteNumber("");
    setTitle("");
    setDuration("1 Month");
    setValidUntil("");
    setCurrency(company?.currency || "INR");
    setExchangeRate(1);
    setOverview("");
    setItems([{ item_number: "1", name: "", description: "", quantity: 1, unit_price: 0, tax_rate: 0, unit: "", is_included: false }]);
    setTaxSettings(initialTaxSettings(company));
    setPaymentSchedule([]);
    setTimeline([]);
    setClientResponsibilities([]);
    setExclusions([]);
    setTermsConditions([]);
    setActiveTab("client");
  };

  // Open edit modal
  const handleEditClick = (quote: any) => {
    setEditQuoteId(quote.id);
    if (quote.lead) {
      setClientType("lead");
      setSelectedLeadId(quote.lead);
    } else if (quote.customer) {
      setClientType("customer");
      setSelectedCustomerId(quote.customer);
    } else {
      setClientType("custom");
    }
    setSelectedDealId(quote.deal || null);
    setClientName(quote.client_name || quote.customer_details?.name || quote.lead_details?.name || "");
    setClientAddress(quote.client_address || quote.customer_details?.address || "");
    setClientPhone(quote.client_phone || quote.customer_details?.phone || quote.lead_details?.mobile || "");
    setQuoteNumber(quote.quote_number || "");
    setTitle(quote.title || "");
    setDuration(quote.duration || "1 Month");
    setValidUntil(quote.valid_until || "");
    setCurrency(quote.currency || company?.currency || "INR");
    setExchangeRate(parseFloat(quote.exchange_rate || "1") || 1);
    setOverview(quote.overview || "");
    
    setItems(quote.items && quote.items.length > 0 ? quote.items : [
      { item_number: "1", name: "", description: "", quantity: 1, unit_price: 0, tax_rate: 0, unit: "", is_included: false }
    ]);
    setTaxSettings(taxSettingsFromDoc(quote, company));
    setPaymentSchedule(quote.payment_schedule || []);
    setTimeline(quote.timeline || []);
    setClientResponsibilities(quote.client_responsibilities || []);
    setExclusions(quote.exclusions || []);
    setTermsConditions(quote.terms_conditions || []);
    setActiveTab("client");
    setIsModalOpen(true);
  };

  const quoteNumberCheck = useQuoteNumberAvailability(
    quoteNumber,
    editQuoteId,
    isModalOpen,
    quotes
  );
  const isQuoteNumberMissing = Boolean(editQuoteId && !quoteNumber.trim());

  useEffect(() => {
    if (!isModalOpen || editQuoteId) return;
    let cancelled = false;
    fetchNextQuoteNumber()
      .then((nextNum) => {
        if (!cancelled && nextNum) {
          setQuoteNumber((prev) => (prev.trim() ? prev : nextNum));
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [isModalOpen, editQuoteId]);

  // Submit quote
  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    if (quoteNumberCheck.isDuplicate) {
      toast.error(quoteNumberCheck.errorMessage || "Quote number already exists.");
      return;
    }
    if (isQuoteNumberMissing) {
      toast.error("Quote number cannot be blank.");
      return;
    }
    if (!title.trim()) {
      toast.error("Please provide a Quotation Title");
      return;
    }
    const validItems = items.filter(it => it.name.trim() !== "");
    if (validItems.length === 0) {
      toast.error("Please add at least one line item deliverable");
      return;
    }

    const trimmedQuoteNumber = quoteNumber.trim();
    const payload: any = {
      ...(trimmedQuoteNumber ? { quote_number: trimmedQuoteNumber } : {}),
      title,
      duration,
      currency,
      ...(currency !== baseCurrency && exchangeRate > 0 && exchangeRate !== 1 ? { exchange_rate: exchangeRate } : {}),
      overview,
      client_name: clientName,
      client_address: clientAddress,
      client_phone: clientPhone,
      items: validItems.map((it) => ({ ...it, ...lineTaxFields(it, taxSettings) })),
      ...taxPayload(taxSettings),
      payment_schedule: paymentSchedule,
      timeline,
      client_responsibilities: clientResponsibilities,
      exclusions,
      terms_conditions: termsConditions,
    };

    if (clientType === "lead" && selectedLeadId) {
      payload.lead = selectedLeadId;
    } else if (clientType === "customer" && selectedCustomerId) {
      payload.customer = selectedCustomerId;
    }
    if (selectedDealId) payload.deal = selectedDealId;
    if (validUntil) payload.valid_until = validUntil;

    if (editQuoteId) {
      updateMutation.mutate({ id: editQuoteId, payload }, {
        onSuccess: () => {
          toast.success("Quotation updated successfully");
          setIsModalOpen(false);
          resetForm();
        },
        onError: (err: any) => {
          const data = err?.response?.data;
          const numErr = Array.isArray(data?.quote_number) ? data.quote_number[0] : data?.quote_number;
          toast.error(numErr || "Failed to update quotation");
        }
      });
    } else {
      createMutation.mutate(payload, {
        onSuccess: () => {
          toast.success("Executive Quotation created successfully");
          setIsModalOpen(false);
          resetForm();
        },
        onError: (err: any) => {
          const data = err?.response?.data;
          const numErr = Array.isArray(data?.quote_number) ? data.quote_number[0] : data?.quote_number;
          toast.error(numErr || "Failed to create quotation");
        }
      });
    }
  };

  // Handle PDF Preview in new tab
  const handleOpenPdf = async (id: number) => {
    try {
      setPdfLoadingId(id);
      await openQuotePdfInNewTab(id);
    } catch (e: any) {
      const msg = e?.response?.data?.detail || e?.message || "Failed to generate PDF";
      toast.error(typeof msg === "string" ? msg : "Failed to generate PDF");
    } finally {
      setPdfLoadingId(null);
    }
  };

  // Handle PDF Download
  const handleDownloadPdf = async (id: number, quoteNumber: string) => {
    try {
      setPdfLoadingId(id);
      await downloadQuotePdf(id, quoteNumber);
      toast.success("Quotation PDF downloaded");
    } catch (e: any) {
      const msg = e?.response?.data?.detail || e?.message || "Failed to download PDF";
      toast.error(typeof msg === "string" ? msg : "Failed to download PDF");
    } finally {
      setPdfLoadingId(null);
    }
  };

  const copyToClipboard = (token: string) => {
    const url = `${window.location.origin}/public/quote/${token}`;
    navigator.clipboard.writeText(url);
    setCopiedLink(token);
    setTimeout(() => setCopiedLink(null), 2000);
  };

  const { kpis, counts, filteredQuotes } = useMemo(() => {
    let totalQuoted = 0;
    let totalAccepted = 0;
    let totalSent = 0;
    let totalDraft = 0;
    const statusCounts = {
      all: quotes.length,
      draft: 0,
      sent: 0,
      accepted: 0,
      declined: 0,
      expired: 0,
    };

    for (const item of quotes) {
      const amt = parseFloat(item.total || "0") || 0;
      totalQuoted += amt;
      const st = (item.status || "draft") as keyof typeof statusCounts;
      if (st in statusCounts) {
        statusCounts[st] += 1;
      }
      if (st === "accepted") totalAccepted += amt;
      else if (st === "sent") totalSent += amt;
      else if (st === "draft") totalDraft += amt;
    }

    const decided = statusCounts.accepted + statusCounts.declined;
    const winRate = decided > 0
      ? Math.round((statusCounts.accepted / decided) * 100)
      : statusCounts.all > 0
      ? Math.round((statusCounts.accepted / statusCounts.all) * 100)
      : 0;

    const q = searchQuery.trim().toLowerCase();
    const filtered = quotes.filter((item: any) => {
      if (statusFilter !== "all" && item.status !== statusFilter) return false;
      if (!q) return true;
      return (
        (item.title && item.title.toLowerCase().includes(q)) ||
        (item.quote_number && item.quote_number.toLowerCase().includes(q)) ||
        (item.client_name && item.client_name.toLowerCase().includes(q)) ||
        (item.lead_details?.name && item.lead_details.name.toLowerCase().includes(q)) ||
        (item.customer_details?.name && item.customer_details.name.toLowerCase().includes(q))
      );
    });

    return {
      kpis: { totalQuoted, totalAccepted, totalSent, totalDraft, winRate },
      counts: statusCounts,
      filteredQuotes: filtered,
    };
  }, [quotes, searchQuery, statusFilter]);

  return (
    <>
      <div className="p-4 sm:p-6 md:p-8 w-full min-w-0 max-w-[1400px] mx-auto space-y-6 animate-fade-in">
        {/* Page Header */}
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
          <div className="min-w-0">
            <h1 className="text-2xl font-semibold text-ink">Quotations &amp; Proposals</h1>
            <p className="text-muted text-sm mt-1">
              Draft statements of work, share e-signature links, and export executive proposal PDFs.
            </p>
          </div>
          <button
            type="button"
            onClick={() => {
              resetForm();
              const defaultTpl = templates.find((t) => t.is_default);
              if (defaultTpl) {
                applyTemplate(defaultTpl);
              } else if (isBrandLumeo) {
                handleLoadPreset();
              }
              setIsModalOpen(true);
            }}
            className="bg-ink text-paper px-4 py-2 rounded-lg text-sm font-medium hover:opacity-90 transition-opacity flex items-center justify-center gap-2 shadow-sm w-full sm:w-auto shrink-0"
          >
            <Plus className="w-4 h-4" />
            New Quotation
          </button>
        </div>

        {/* ── Summary KPI Cards ──────────────────────────────────────────────── */}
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
              <div className="text-[11px] font-semibold uppercase tracking-wider text-muted">Total Quoted</div>
              <div className="text-xl font-bold text-ink tabular-nums truncate mt-0.5">
                {formatCurrency(kpis.totalQuoted, baseCurrency)}
              </div>
              <div className="text-[11px] text-muted mt-0.5">{counts.all} total quotations</div>
            </div>
          </button>

          <button
            type="button"
            onClick={() => setStatusFilter("accepted")}
            className={`text-left p-4 sm:p-5 rounded-xl border transition-all bg-paper shadow-2xs min-w-0 flex items-center gap-3.5 cursor-pointer ${
              statusFilter === "accepted" ? "border-emerald-500 ring-1 ring-emerald-500/20" : "border-line hover:border-emerald-300"
            }`}
          >
            <div className="w-10 h-10 rounded-lg bg-emerald-50 border border-emerald-200 flex items-center justify-center shrink-0">
              <CheckCircle2 className="w-5 h-5 text-emerald-700" />
            </div>
            <div className="min-w-0">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-emerald-700">Accepted</div>
              <div className="text-xl font-bold text-emerald-700 tabular-nums truncate mt-0.5">
                {formatCurrency(kpis.totalAccepted, baseCurrency)}
              </div>
              <div className="text-[11px] text-muted mt-0.5">{kpis.winRate}% acceptance • {counts.accepted} won</div>
            </div>
          </button>

          <button
            type="button"
            onClick={() => setStatusFilter("sent")}
            className={`text-left p-4 sm:p-5 rounded-xl border transition-all bg-paper shadow-2xs min-w-0 flex items-center gap-3.5 cursor-pointer ${
              statusFilter === "sent" ? "border-sky-500 ring-1 ring-sky-500/20" : "border-line hover:border-sky-300"
            }`}
          >
            <div className="w-10 h-10 rounded-lg bg-sky-50 border border-sky-200 flex items-center justify-center shrink-0">
              <Send className="w-5 h-5 text-sky-700" />
            </div>
            <div className="min-w-0">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-sky-700">Sent / Open</div>
              <div className="text-xl font-bold text-sky-700 tabular-nums truncate mt-0.5">
                {formatCurrency(kpis.totalSent, baseCurrency)}
              </div>
              <div className="text-[11px] text-muted mt-0.5">{counts.sent} awaiting approval</div>
            </div>
          </button>

          <button
            type="button"
            onClick={() => setStatusFilter("draft")}
            className={`text-left p-4 sm:p-5 rounded-xl border transition-all bg-paper shadow-2xs min-w-0 flex items-center gap-3.5 cursor-pointer ${
              statusFilter === "draft" ? "border-amber-500 ring-1 ring-amber-500/20" : "border-line hover:border-amber-300"
            }`}
          >
            <div className="w-10 h-10 rounded-lg bg-amber-50 border border-amber-200 flex items-center justify-center shrink-0">
              <Clock className="w-5 h-5 text-amber-700" />
            </div>
            <div className="min-w-0">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-amber-700">Drafts</div>
              <div className="text-xl font-bold text-amber-700 tabular-nums truncate mt-0.5">
                {formatCurrency(kpis.totalDraft, baseCurrency)}
              </div>
              <div className="text-[11px] text-muted mt-0.5">
                {counts.draft} drafts • {counts.declined + counts.expired} closed
              </div>
            </div>
          </button>
        </div>

        {/* ── Filter Tabs, Search & Table ─────────────────────────────────────── */}
        <div className="bg-paper border border-line rounded-xl overflow-hidden shadow-sm w-full min-w-0">
          <div className="p-4 border-b border-line flex flex-col lg:flex-row lg:items-center justify-between gap-3 bg-bone-2">
            <div className="flex items-center gap-1.5 flex-wrap">
              {(
                [
                  { id: "all", label: "All", count: counts.all },
                  { id: "draft", label: "Draft", count: counts.draft },
                  { id: "sent", label: "Sent", count: counts.sent },
                  { id: "accepted", label: "Accepted", count: counts.accepted },
                  { id: "declined", label: "Declined", count: counts.declined },
                  { id: "expired", label: "Expired", count: counts.expired },
                ] as const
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
                  <span
                    className={`text-[10px] px-1.5 py-0.2 rounded-full ${
                      statusFilter === tab.id ? "bg-paper/20 text-paper" : "bg-bone-2 text-ink"
                    }`}
                  >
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
                placeholder="Search quote #, title, or client..."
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
          ) : filteredQuotes.length === 0 ? (
            <EmptyState
              icon={FileText}
              title={quotes.length === 0 ? "No quotations found" : "No matching quotations"}
              description={
                quotes.length === 0
                  ? "Create a statement of work proposal for your leads or clients to send executive quotations."
                  : "Try clearing the search query or switching status filter tabs."
              }
            />
          ) : (
            <>
              {/* Desktop Table */}
              <div className="hidden md:block overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="border-b border-line text-[11px] font-semibold uppercase tracking-wider text-muted bg-bone-2/70">
                      <th className="py-3 px-4">Quote</th>
                      <th className="py-3 px-3">Prepared For</th>
                      <th className="py-3 px-3">Status</th>
                      <th className="py-3 px-3 text-right">Total</th>
                      <th className="py-3 px-4 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line text-sm">
                    {filteredQuotes.map((quote: any) => {
                      const clientDisp =
                        quote.client_name ||
                        quote.lead_details?.name ||
                        quote.customer_details?.name ||
                        quote.deal_details?.title ||
                        "—";
                      const clientSub =
                        quote.client_address ||
                        quote.client_phone ||
                        quote.customer_details?.email ||
                        "";
                      const isLeadSource = !!quote.lead;

                      return (
                        <tr key={quote.id} className="hover:bg-bone-2/60 transition-colors">
                          <td className="py-3 px-4 max-w-[260px]">
                            <div className="font-mono font-semibold text-ink text-[13px] truncate">
                              {quote.quote_number}
                            </div>
                            <div className="text-xs text-muted truncate mt-0.5">
                              {quote.title || "Untitled Quote"} · {quote.duration || "1 Month"}
                            </div>
                          </td>
                          <td className="py-3 px-3 max-w-[230px]">
                            <div className="flex items-center gap-1.5 min-w-0">
                              <span className="text-[10px] uppercase font-semibold px-1.5 py-0.5 rounded bg-bone-2 text-muted border border-line shrink-0">
                                {isLeadSource ? "Lead" : "Client"}
                              </span>
                              <span className="font-medium text-ink truncate" title={clientDisp}>
                                {clientDisp}
                              </span>
                            </div>
                            {clientSub && (
                              <div className="text-xs text-muted truncate mt-0.5" title={clientSub}>
                                {clientSub}
                              </div>
                            )}
                          </td>
                          <td className="py-3 px-3 whitespace-nowrap">
                            <select
                              value={quote.status}
                              onChange={(e) =>
                                updateMutation.mutate({ id: quote.id, payload: { status: e.target.value } })
                              }
                              className={`px-2.5 py-1 rounded-full text-xs font-medium capitalize outline-none transition-colors border cursor-pointer ${
                                quote.status === "accepted"
                                  ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                                  : quote.status === "sent"
                                  ? "bg-sky-50 text-sky-700 border-sky-200"
                                  : quote.status === "declined"
                                  ? "bg-rose-50 text-rose-700 border-rose-200"
                                  : quote.status === "expired"
                                  ? "bg-amber-50 text-amber-700 border-amber-200"
                                  : "bg-bone text-ink border-line"
                              }`}
                            >
                              <option value="draft">Draft</option>
                              <option value="sent">Sent</option>
                              <option value="accepted">Accepted</option>
                              <option value="declined">Declined</option>
                              <option value="expired">Expired</option>
                            </select>
                          </td>
                          <td className="py-3 px-3 font-semibold text-ink text-right whitespace-nowrap tabular-nums">
                            {formatCurrency(parseFloat(quote.total || "0"), baseCurrency)}
                          </td>
                          <td className="py-3 px-4 text-right whitespace-nowrap">
                            <div className="flex items-center justify-end gap-1">
                              <button
                                type="button"
                                onClick={() => handleOpenPdf(quote.id)}
                                disabled={pdfLoadingId === quote.id}
                                className="p-1.5 text-ink hover:bg-bone-2 rounded-md transition-colors border border-line"
                                title="Preview 2-page PDF"
                              >
                                {pdfLoadingId === quote.id ? (
                                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                                ) : (
                                  <Eye className="w-3.5 h-3.5" />
                                )}
                              </button>
                              <button
                                type="button"
                                onClick={() => handleDownloadPdf(quote.id, quote.quote_number)}
                                disabled={pdfLoadingId === quote.id}
                                className="p-1.5 text-ink hover:bg-bone-2 rounded-md transition-colors border border-line"
                                title="Download PDF"
                              >
                                <Download className="w-3.5 h-3.5" />
                              </button>
                              <ShareButton docType="quote" docId={quote.id} className="p-1.5" />
                              <Link
                                href={`/delivery-notes?source=quote&id=${quote.id}`}
                                className="p-1.5 text-ink hover:bg-bone-2 rounded-md transition-colors border border-line"
                                title="Create Delivery Note"
                              >
                                <Truck className="w-3.5 h-3.5" />
                              </Link>
                              <button
                                type="button"
                                onClick={() => handleEditClick(quote)}
                                className="p-1.5 text-ink hover:bg-bone-2 rounded-md transition-colors border border-line"
                                title="Edit Quote"
                              >
                                <Edit2 className="w-3.5 h-3.5" />
                              </button>
                              <button
                                type="button"
                                onClick={() => copyToClipboard(quote.public_token)}
                                className="p-1.5 text-ink hover:bg-bone-2 rounded-md transition-colors border border-line"
                                title="Copy E-Signature Link"
                              >
                                {copiedLink === quote.public_token ? (
                                  <Check className="w-3.5 h-3.5 text-emerald-600" />
                                ) : (
                                  <Copy className="w-3.5 h-3.5" />
                                )}
                              </button>
                              <button
                                type="button"
                                onClick={() => {
                                  if (confirm("Are you sure you want to delete this quotation?")) {
                                    deleteMutation.mutate(quote.id);
                                  }
                                }}
                                className="p-1.5 text-rose-600 hover:bg-rose-50 rounded-md transition-colors border border-line"
                                title="Delete Quote"
                              >
                                <Trash2 className="w-3.5 h-3.5" />
                              </button>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {/* Mobile Stacked Cards */}
              <div className="md:hidden divide-y divide-line">
                {filteredQuotes.map((quote: any) => {
                  const clientDisp =
                    quote.client_name ||
                    quote.lead_details?.name ||
                    quote.customer_details?.name ||
                    quote.deal_details?.title ||
                    "—";
                  const isLeadSource = !!quote.lead;

                  return (
                    <div key={quote.id} className="p-4 space-y-3 bg-paper">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="font-mono font-semibold text-sm text-ink truncate">
                            {quote.quote_number}
                          </div>
                          <div className="text-xs text-muted truncate mt-0.5">
                            {quote.title || "Untitled Quote"} · {quote.duration || "1 Month"}
                          </div>
                        </div>
                        <div className="font-bold text-sm text-ink tabular-nums shrink-0">
                          {formatCurrency(parseFloat(quote.total || "0"), baseCurrency)}
                        </div>
                      </div>

                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-1.5 min-w-0">
                          <span className="text-[10px] uppercase font-semibold px-1.5 py-0.5 rounded bg-bone-2 text-muted border border-line shrink-0">
                            {isLeadSource ? "Lead" : "Client"}
                          </span>
                          <span className="text-xs font-medium text-ink truncate">{clientDisp}</span>
                        </div>
                        <select
                          value={quote.status}
                          onChange={(e) =>
                            updateMutation.mutate({ id: quote.id, payload: { status: e.target.value } })
                          }
                          className={`px-2 py-0.5 rounded-full text-[11px] font-medium capitalize border cursor-pointer shrink-0 ${
                            quote.status === "accepted"
                              ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                              : quote.status === "sent"
                              ? "bg-sky-50 text-sky-700 border-sky-200"
                              : quote.status === "declined"
                              ? "bg-rose-50 text-rose-700 border-rose-200"
                              : quote.status === "expired"
                              ? "bg-amber-50 text-amber-700 border-amber-200"
                              : "bg-bone text-ink border-line"
                          }`}
                        >
                          <option value="draft">Draft</option>
                          <option value="sent">Sent</option>
                          <option value="accepted">Accepted</option>
                          <option value="declined">Declined</option>
                          <option value="expired">Expired</option>
                        </select>
                      </div>

                      <div className="flex flex-wrap items-center gap-1.5 pt-1">
                        <button
                          type="button"
                          onClick={() => handleOpenPdf(quote.id)}
                          disabled={pdfLoadingId === quote.id}
                          className="px-2.5 py-1 text-xs font-medium text-ink bg-bone border border-line rounded-md flex items-center gap-1"
                        >
                          <Eye className="w-3.5 h-3.5" />
                          PDF
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDownloadPdf(quote.id, quote.quote_number)}
                          disabled={pdfLoadingId === quote.id}
                          className="p-1.5 text-ink border border-line rounded-md"
                          title="Download PDF"
                        >
                          <Download className="w-3.5 h-3.5" />
                        </button>
                        <ShareButton docType="quote" docId={quote.id} className="p-1.5" />
                        <Link
                          href={`/delivery-notes?source=quote&id=${quote.id}`}
                          className="p-1.5 text-ink border border-line rounded-md"
                          title="Create Delivery Note"
                        >
                          <Truck className="w-3.5 h-3.5" />
                        </Link>
                        <button
                          type="button"
                          onClick={() => handleEditClick(quote)}
                          className="p-1.5 text-ink border border-line rounded-md"
                          title="Edit"
                        >
                          <Edit2 className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => copyToClipboard(quote.public_token)}
                          className="p-1.5 text-ink border border-line rounded-md"
                          title="Copy link"
                        >
                          {copiedLink === quote.public_token ? (
                            <Check className="w-3.5 h-3.5 text-emerald-600" />
                          ) : (
                            <Copy className="w-3.5 h-3.5" />
                          )}
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            if (confirm("Are you sure you want to delete this quotation?")) {
                              deleteMutation.mutate(quote.id);
                            }
                          }}
                          className="p-1.5 text-rose-600 border border-line rounded-md ml-auto"
                          title="Delete"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            </>
          )}
        </div>
      </div>

      {/* ══════════════════════════════════════════════════════════════════════════
          EXECUTIVE SOW PROPOSAL STUDIO MODAL
          ══════════════════════════════════════════════════════════════════════════ */}
      {isModalOpen && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center p-2 sm:p-4 bg-black/50 backdrop-blur-sm animate-fade-in">
          <div className="bg-paper border border-line rounded-2xl shadow-2xl w-full max-w-4xl max-h-[94dvh] sm:max-h-[92vh] overflow-hidden flex flex-col">
            
            {/* Modal Header */}
            <div className="px-4 sm:px-6 py-3 sm:py-4 border-b border-line flex items-start sm:items-center justify-between gap-3 bg-bone shrink-0">
              <div className="min-w-0 flex-1">
                <span className="inline-block max-w-full truncate text-[10px] sm:text-[11px] font-bold uppercase tracking-wider text-emerald-700 bg-emerald-100/70 px-2 py-0.5 rounded">
                  {company?.name ? `${company.name} Proposal Studio` : "Executive Proposal Studio"}
                </span>
                <h2 className="text-base sm:text-lg font-bold text-ink mt-1 leading-snug">
                  {editQuoteId ? "Edit Quotation Statement of Work" : "Create New Quotation SOW"}
                </h2>
              </div>
              <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
                {/* Templates Dropdown Button & Menu */}
                <div className="relative">
                  <button
                    type="button"
                    onClick={() => setIsTemplatesOpen(!isTemplatesOpen)}
                    className="px-2.5 sm:px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors flex items-center gap-1.5 shadow-sm bg-paper hover:bg-bone border border-line text-ink whitespace-nowrap"
                    title="Load or manage company proposal templates"
                  >
                    <Sparkles className="w-3.5 h-3.5 text-emerald-600" />
                    <span>Templates</span>
                    {templates.length > 0 && (
                      <span className="bg-emerald-100 text-emerald-800 text-[10px] font-bold px-1.5 py-0.5 rounded-full">
                        {templates.length}
                      </span>
                    )}
                    <ChevronDown className="w-3.5 h-3.5 text-muted" />
                  </button>

                  {/* Dropdown Menu */}
                  {isTemplatesOpen && (
                    <>
                      <div
                        className="fixed inset-0 z-40"
                        onClick={() => setIsTemplatesOpen(false)}
                      />
                      <div className="absolute right-0 mt-2 w-[calc(100vw-2rem)] max-w-xs sm:w-80 bg-paper border border-line rounded-xl shadow-xl z-50 p-2 text-left animate-in fade-in-50 zoom-in-95">
                        <div className="px-3 py-2 border-b border-line flex items-center justify-between">
                          <span className="text-[11px] font-bold uppercase tracking-wider text-muted">
                            Company Templates
                          </span>
                          <span className="text-[11px] text-muted">
                            {templates.length} {templates.length === 1 ? "template" : "templates"}
                          </span>
                        </div>

                        <div className="max-h-64 overflow-y-auto py-1 space-y-1">
                          {templates.map((tpl) => (
                            <div
                              key={tpl.id}
                              onClick={() => applyTemplate(tpl)}
                              className="w-full text-left px-3 py-2 rounded-lg hover:bg-bone-2 transition-colors flex items-center justify-between group cursor-pointer"
                            >
                              <div className="flex-1 min-w-0 pr-2">
                                <div className="flex items-center gap-1.5">
                                  <span className="text-xs font-semibold text-ink truncate">{tpl.name}</span>
                                  {tpl.is_default && (
                                    <span className="text-[9px] font-bold px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800 border border-emerald-300">
                                      Default
                                    </span>
                                  )}
                                </div>
                                <div className="text-[11px] text-muted truncate">
                                  {(tpl.items || []).length} deliverables • {tpl.duration || "1 Month"}
                                </div>
                              </div>
                              <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                                <button
                                  type="button"
                                  onClick={(e) => handleDeleteTemplate(e, tpl.id, tpl.name)}
                                  className="p-1 rounded hover:bg-red-50 text-muted hover:text-red-600 transition-colors"
                                  title="Delete template"
                                >
                                  <Trash2 className="w-3.5 h-3.5" />
                                </button>
                              </div>
                            </div>
                          ))}

                          {templates.length === 0 && (
                            <div className="px-3 py-4 text-center text-xs text-muted">
                              No custom templates saved yet.
                            </div>
                          )}
                        </div>

                        <div className="pt-2 border-t border-line space-y-1">
                          <button
                            type="button"
                            onClick={() => {
                              setIsTemplatesOpen(false);
                              setIsSaveTemplateModalOpen(true);
                            }}
                            className="w-full px-3 py-2 text-xs font-semibold rounded-lg bg-emerald-50 hover:bg-emerald-100 text-emerald-800 flex items-center gap-2 transition-colors"
                          >
                            <BookmarkPlus className="w-3.5 h-3.5 text-emerald-700" />
                            Save Current as New Template...
                          </button>

                          <button
                            type="button"
                            onClick={() => {
                              handleLoadPreset();
                              setIsTemplatesOpen(false);
                            }}
                            className="w-full px-3 py-1.5 text-[11px] font-medium rounded-lg text-muted hover:text-ink hover:bg-bone-2 flex items-center gap-2 transition-colors"
                          >
                            <Sparkles className="w-3 h-3 text-muted" />
                            {isBrandLumeo ? "Reload BrandLumeo Starter Scope" : "Load Sample Agency Starter Scope"}
                          </button>
                        </div>
                      </div>
                    </>
                  )}
                </div>

                <button 
                  onClick={() => setIsModalOpen(false)} 
                  className="text-muted hover:text-ink text-2xl font-light w-8 h-8 rounded-lg grid place-items-center hover:bg-bone-2 transition-colors"
                >
                  &times;
                </button>
              </div>
            </div>

            {/* Studio Navigation Tabs */}
            <div className="flex border-b border-line bg-bone-2 px-3 sm:px-6 pt-2 gap-1 sm:gap-2 overflow-x-auto text-xs font-semibold shrink-0">
              <button
                type="button"
                onClick={() => setActiveTab("client")}
                className={`pb-2.5 px-2.5 sm:px-3 border-b-2 flex items-center gap-1.5 transition-colors whitespace-nowrap shrink-0 ${
                  activeTab === "client" ? "border-emerald-600 text-emerald-700 font-bold" : "border-transparent text-muted hover:text-ink"
                }`}
              >
                <User className="w-3.5 h-3.5" />
                1. Client &amp; Meta
              </button>
              <button
                type="button"
                onClick={() => setActiveTab("scope")}
                className={`pb-2.5 px-2.5 sm:px-3 border-b-2 flex items-center gap-1.5 transition-colors whitespace-nowrap shrink-0 ${
                  activeTab === "scope" ? "border-emerald-600 text-emerald-700 font-bold" : "border-transparent text-muted hover:text-ink"
                }`}
              >
                <Layers className="w-3.5 h-3.5" />
                2. Scope &amp; Pricing ({items.length} items)
              </button>
              <button
                type="button"
                onClick={() => setActiveTab("schedule")}
                className={`pb-2.5 px-2.5 sm:px-3 border-b-2 flex items-center gap-1.5 transition-colors whitespace-nowrap shrink-0 ${
                  activeTab === "schedule" ? "border-emerald-600 text-emerald-700 font-bold" : "border-transparent text-muted hover:text-ink"
                }`}
              >
                <DollarSign className="w-3.5 h-3.5" />
                3. Payment &amp; Timeline
              </button>
              <button
                type="button"
                onClick={() => setActiveTab("terms")}
                className={`pb-2.5 px-2.5 sm:px-3 border-b-2 flex items-center gap-1.5 transition-colors whitespace-nowrap shrink-0 ${
                  activeTab === "terms" ? "border-emerald-600 text-emerald-700 font-bold" : "border-transparent text-muted hover:text-ink"
                }`}
              >
                <ShieldAlert className="w-3.5 h-3.5" />
                4. Responsibilities &amp; Terms
              </button>
            </div>

            {/* Modal Body Form */}
            <form onSubmit={handleSave} id="quote-studio-form" className="p-4 sm:p-6 overflow-y-auto flex-1 min-h-0 space-y-5 sm:space-y-6">
              
              {/* TAB 1: CLIENT & META */}
              {activeTab === "client" && (
                <div className="space-y-5 animate-fade-in">
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <button
                      type="button"
                      onClick={() => setClientType("lead")}
                      className={`p-3 rounded-xl border text-left transition-all ${
                        clientType === "lead" ? "border-blue-500 bg-blue-50/60 ring-2 ring-blue-500/20" : "border-line bg-bone hover:border-slate-300"
                      }`}
                    >
                      <div className="text-xs font-bold uppercase tracking-wider text-blue-700">Link from Lead</div>
                      <div className="text-xs text-muted mt-1">Pre-fill contact from qualified lead</div>
                    </button>
                    <button
                      type="button"
                      onClick={() => setClientType("customer")}
                      className={`p-3 rounded-xl border text-left transition-all ${
                        clientType === "customer" ? "border-purple-500 bg-purple-50/60 ring-2 ring-purple-500/20" : "border-line bg-bone hover:border-slate-300"
                      }`}
                    >
                      <div className="text-xs font-bold uppercase tracking-wider text-purple-700">Existing Customer</div>
                      <div className="text-xs text-muted mt-1">Select from registered CRM clients</div>
                    </button>
                    <button
                      type="button"
                      onClick={() => setClientType("custom")}
                      className={`p-3 rounded-xl border text-left transition-all ${
                        clientType === "custom" ? "border-emerald-500 bg-emerald-50/60 ring-2 ring-emerald-500/20" : "border-line bg-bone hover:border-slate-300"
                      }`}
                    >
                      <div className="text-xs font-bold uppercase tracking-wider text-emerald-700">Custom Recipient</div>
                      <div className="text-xs text-muted mt-1">Type custom name, phone &amp; address</div>
                    </button>
                  </div>

                  {clientType === "lead" && (
                    <div>
                      <label className="block text-xs font-bold uppercase text-ink mb-1.5">Select Lead *</label>
                      <select
                        value={selectedLeadId || ""}
                        onChange={(e) => handleLeadSelect(e.target.value)}
                        className="w-full px-3 py-2 bg-bone border border-line rounded-lg text-sm outline-none focus:border-ink transition-colors"
                      >
                        <option value="">Choose a lead to quote...</option>
                        {leads.map((l: any) => (
                          <option key={l.id} value={l.id}>{l.name} {l.company ? `(${l.company})` : ""}</option>
                        ))}
                      </select>
                    </div>
                  )}

                  {clientType === "customer" && (
                    <div>
                      <label className="block text-xs font-bold uppercase text-ink mb-1.5">Select Customer *</label>
                      <select
                        value={selectedCustomerId || ""}
                        onChange={(e) => handleCustomerSelect(e.target.value)}
                        className="w-full px-3 py-2 bg-bone border border-line rounded-lg text-sm outline-none focus:border-ink transition-colors"
                      >
                        <option value="">Choose a customer...</option>
                        {customers.map((c: any) => (
                          <option key={c.id} value={c.id}>{c.name} {c.company_name ? `(${c.company_name})` : ""}</option>
                        ))}
                      </select>
                    </div>
                  )}

                  {/* Client Snapshot Details */}
                  <div className="p-4 bg-bone-2 border border-line rounded-xl grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <div>
                      <label className="block text-xs font-semibold text-muted mb-1">Prepared For (Client Name) *</label>
                      <input
                        type="text"
                        required
                        value={clientName}
                        onChange={(e) => setClientName(e.target.value)}
                        placeholder="Client or company name"
                        className="w-full px-3 py-1.5 bg-bone border border-line rounded-md text-sm outline-none focus:border-ink"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-muted mb-1">Client Address</label>
                      <input
                        type="text"
                        value={clientAddress}
                        onChange={(e) => setClientAddress(e.target.value)}
                        placeholder="Street, city, postal code"
                        className="w-full px-3 py-1.5 bg-bone border border-line rounded-md text-sm outline-none focus:border-ink"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-muted mb-1">Client Phone / Mobile</label>
                      <input
                        type="text"
                        value={clientPhone}
                        onChange={(e) => setClientPhone(e.target.value)}
                        placeholder="Phone or mobile number"
                        className="w-full px-3 py-1.5 bg-bone border border-line rounded-md text-sm outline-none focus:border-ink"
                      />
                    </div>
                  </div>

                  {/* Proposal Metadata */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-4">
                    <div className="sm:col-span-2 md:col-span-4">
                      <label className="block text-xs font-bold uppercase text-ink mb-1.5">
                        Quote Number {editQuoteId ? "*" : "(Auto-loaded)"}
                      </label>
                      <div className="relative">
                        <input
                          type="text"
                          required={Boolean(editQuoteId)}
                          maxLength={50}
                          value={quoteNumber}
                          onChange={(e) => setQuoteNumber(e.target.value)}
                          placeholder={editQuoteId ? "Enter quote number" : "Auto-loaded next number"}
                          className={`w-full px-3 py-2 bg-bone border rounded-lg text-sm font-mono outline-none transition-colors ${
                            quoteNumberCheck.isDuplicate || isQuoteNumberMissing
                              ? "border-rose-500 focus:border-rose-600 text-rose-700"
                              : "border-line focus:border-ink"
                          }`}
                        />
                        {quoteNumberCheck.isChecking && (
                          <Loader2 className="w-4 h-4 animate-spin text-muted absolute right-3 top-1/2 -translate-y-1/2" />
                        )}
                      </div>
                      {quoteNumberCheck.isDuplicate ? (
                        <p className="text-xs text-rose-600 mt-1 font-medium">{quoteNumberCheck.errorMessage}</p>
                      ) : isQuoteNumberMissing ? (
                        <p className="text-xs text-rose-600 mt-1 font-medium">Quote number cannot be blank.</p>
                      ) : null}
                    </div>

                    <div className="sm:col-span-2">
                      <label className="block text-xs font-bold uppercase text-ink mb-1.5">Quotation / Package Title *</label>
                      <input
                        type="text"
                        required
                        value={title}
                        onChange={(e) => setTitle(e.target.value)}
                        placeholder={isBrandLumeo ? "e.g. Growth Package" : "e.g. Website Revamp / Supply Order / Consulting"}
                        className="w-full px-3 py-2 bg-bone border border-line rounded-lg text-sm font-semibold outline-none focus:border-ink"
                      />
                    </div>

                    <div>
                      <label className="block text-xs font-bold uppercase text-ink mb-1.5">Duration</label>
                      <input
                        type="text"
                        value={duration}
                        onChange={(e) => setDuration(e.target.value)}
                        placeholder="e.g. 1 Month"
                        className="w-full px-3 py-2 bg-bone border border-line rounded-lg text-sm outline-none focus:border-ink"
                      />
                    </div>

                    <div>
                      <label className="block text-xs font-bold uppercase text-ink mb-1.5">Valid Until</label>
                      <input
                        type="date"
                        value={validUntil}
                        onChange={(e) => setValidUntil(e.target.value)}
                        className="w-full px-3 py-2 bg-bone border border-line rounded-lg text-sm outline-none focus:border-ink"
                      />
                    </div>

                    <CurrencyPicker
                      label="Quote Currency"
                      currency={currency}
                      rate={exchangeRate}
                      baseCurrency={baseCurrency}
                      onChange={(code, rate) => {
                        if (code !== currency) patchTax({ tax_regime: regimeForCurrency(code, company) });
                        setCurrency(code);
                        setExchangeRate(rate);
                      }}
                    />
                  </div>
                </div>
              )}

              {/* TAB 2: OVERVIEW & SCOPE & PRICING */}
              {activeTab === "scope" && (
                <div className="space-y-6 animate-fade-in">
                  <div>
                    <label className="text-xs font-bold uppercase text-emerald-700 mb-1.5 flex flex-col sm:flex-row sm:items-center justify-between gap-0.5">
                      <span>Executive Overview Narrative</span>
                      <span className="text-[11px] font-normal text-muted normal-case sm:uppercase">Page 1 Executive Summary paragraph</span>
                    </label>
                    <textarea
                      rows={3}
                      value={overview}
                      onChange={(e) => setOverview(e.target.value)}
                      placeholder="Executive overview outlining project background, scope objectives, and deliverables..."
                      className="w-full px-3 py-2 bg-bone border border-line rounded-lg text-sm leading-relaxed outline-none focus:border-ink"
                    />
                  </div>

                  <DocTaxPanel value={taxSettings} onChange={patchTax} docLabel="quote" />

                  <div>
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 mb-3">
                      <div>
                        <h3 className="text-xs font-bold uppercase tracking-wider text-emerald-700">Scope &amp; Pricing Deliverables</h3>
                        <p className="text-xs text-muted">Add parent packages with monetary pricing, and check &apos;Included&apos; for sub-deliverables.</p>
                      </div>
                      <div className="flex flex-wrap items-center gap-2 shrink-0">
                        <button
                          type="button"
                          onClick={() => {
                            const nextNum = `${items.length + 1}`;
                            const rate = taxSettings.taxApplicable ? taxCfg.defaultRate : 0;
                            setItems([...items, { item_number: nextNum, name: "", description: "", quantity: 1, unit_price: 0, tax_rate: rate, tax_category: rate > 0 ? "standard" : "", unit: "", is_included: false }]);
                          }}
                          className="px-2.5 py-1.5 text-xs font-medium bg-bone hover:bg-bone-2 text-ink border border-line rounded-md transition-colors flex items-center gap-1 whitespace-nowrap"
                        >
                          <Plus className="w-3 h-3" /> Add Package Row
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            const nextNum = `1.${items.length}`;
                            setItems([...items, { item_number: nextNum, name: "", description: "", quantity: 1, unit_price: 0, tax_rate: 0, unit: "", is_included: true }]);
                          }}
                          className="px-2.5 py-1.5 text-xs font-medium bg-emerald-50 hover:bg-emerald-100 text-emerald-800 border border-emerald-200 rounded-md transition-colors flex items-center gap-1 whitespace-nowrap"
                        >
                          <Plus className="w-3 h-3" /> Add Sub-Deliverable (Included)
                        </button>
                      </div>
                    </div>

                    <div className="space-y-2.5">
                      {items.map((it, idx) => (
                        <div 
                          key={idx} 
                          className={`p-3 rounded-xl border transition-all ${
                            it.is_included ? "bg-bone/40 border-dashed border-slate-300 ml-2 sm:ml-4" : "bg-bone border-line shadow-xs"
                          }`}
                        >
                          <div className="grid grid-cols-1 sm:grid-cols-12 gap-2.5 items-start">
                            {/* # number */}
                            <div className="sm:col-span-1">
                              <label className="block text-[10px] font-bold text-muted mb-0.5">#</label>
                              <input
                                type="text"
                                value={it.item_number || `${idx + 1}`}
                                onChange={(e) => {
                                  const updated = [...items];
                                  updated[idx].item_number = e.target.value;
                                  setItems(updated);
                                }}
                                className="w-full px-2 py-1 bg-paper border border-line rounded text-xs font-mono font-bold text-center"
                              />
                            </div>

                            {/* Name & Description */}
                            <div className="sm:col-span-5">
                              <label className="block text-[10px] font-bold text-muted mb-0.5">Deliverable Name &amp; Description</label>
                              <input
                                type="text"
                                required
                                value={it.name}
                                onChange={(e) => {
                                  const updated = [...items];
                                  updated[idx].name = e.target.value;
                                  setItems(updated);
                                }}
                                placeholder="e.g. Promotional Videos"
                                className="w-full px-2.5 py-1 bg-paper border border-line rounded text-xs font-semibold outline-none focus:border-ink"
                              />
                              <input
                                type="text"
                                value={it.description || ""}
                                onChange={(e) => {
                                  const updated = [...items];
                                  updated[idx].description = e.target.value;
                                  setItems(updated);
                                }}
                                placeholder="Description (e.g. Concept, scripting, shooting and editing...)"
                                className="w-full mt-1 px-2.5 py-0.8 bg-paper/60 border border-line/80 rounded text-[11px] text-muted outline-none focus:border-ink"
                              />
                            </div>

                            {/* Qty & Unit */}
                            <div className="sm:col-span-2">
                              <label className="block text-[10px] font-bold text-muted mb-0.5">Qty / Unit</label>
                              <div className="flex gap-1">
                                <input
                                  type="number"
                                  min="1"
                                  value={it.quantity}
                                  onChange={(e) => {
                                    const updated = [...items];
                                    updated[idx].quantity = parseInt(e.target.value, 10) || 1;
                                    setItems(updated);
                                  }}
                                  className="w-14 px-1.5 py-1 bg-paper border border-line rounded text-xs text-center"
                                />
                                <input
                                  type="text"
                                  value={it.unit || ""}
                                  onChange={(e) => {
                                    const updated = [...items];
                                    updated[idx].unit = e.target.value;
                                    setItems(updated);
                                  }}
                                  placeholder="Unit"
                                  className="w-full px-1.5 py-1 bg-paper border border-line rounded text-xs"
                                />
                              </div>
                            </div>

                            {/* Rate / Included toggle */}
                            <div className="sm:col-span-3">
                              <div className="flex items-center justify-between mb-0.5">
                                <label className="text-[10px] font-bold text-muted">Rate ({currency})</label>
                                <label className="flex items-center gap-1 cursor-pointer">
                                  <input
                                    type="checkbox"
                                    checked={it.is_included}
                                    onChange={(e) => {
                                      const updated = [...items];
                                      updated[idx].is_included = e.target.checked;
                                      if (e.target.checked) updated[idx].unit_price = 0;
                                      setItems(updated);
                                    }}
                                    className="rounded border-line text-emerald-600 focus:ring-0 w-3 h-3 cursor-pointer"
                                  />
                                  <span className="text-[10px] font-bold text-emerald-700">Included</span>
                                </label>
                              </div>
                              {it.is_included ? (
                                <div className="px-2 py-1 bg-emerald-50 text-emerald-700 border border-emerald-200 rounded text-xs font-semibold text-center italic">
                                  included in package
                                </div>
                              ) : (
                                <input
                                  type="number"
                                  step="0.01"
                                  value={it.unit_price}
                                  onChange={(e) => {
                                    const updated = [...items];
                                    updated[idx].unit_price = parseFloat(e.target.value) || 0;
                                    setItems(updated);
                                  }}
                                  className="w-full px-2 py-1 bg-paper border border-line rounded text-xs font-semibold text-right"
                                />
                              )}
                            </div>

                            {/* Delete item button */}
                            <div className="sm:col-span-1 pt-4 text-right">
                              <button
                                type="button"
                                onClick={() => setItems(items.filter((_, i) => i !== idx))}
                                disabled={items.length <= 1}
                                className="text-muted hover:text-red-600 p-1 rounded transition-colors disabled:opacity-30"
                              >
                                <Trash2 className="w-3.5 h-3.5" />
                              </button>
                            </div>
                          </div>
                          {!it.is_included && taxSettings.taxApplicable && (
                            <div className="mt-2 flex flex-wrap items-center gap-3 sm:pl-[8.33%]">
                              <label className="flex items-center gap-1.5 text-[10px] font-bold text-muted">
                                {taxCfg.taxName}
                                <span className="w-32 font-normal">
                                  <LineTaxRate
                                    regime={taxSettings.tax_regime}
                                    rate={it.tax_rate}
                                    category={it.tax_category}
                                    onChange={(rate, category) => {
                                      const updated = [...items];
                                      updated[idx] = { ...updated[idx], tax_rate: rate, tax_category: category };
                                      setItems(updated);
                                    }}
                                    className="w-full px-2 py-1 bg-paper border border-line rounded text-xs"
                                  />
                                </span>
                              </label>
                              {showHsn && (
                                <label className="flex items-center gap-1.5 text-[10px] font-bold text-muted">
                                  HSN/SAC
                                  <input
                                    type="text"
                                    inputMode="numeric"
                                    maxLength={8}
                                    placeholder="e.g. 998361"
                                    value={it.hsn_sac_code || ""}
                                    onChange={(e) => {
                                      const updated = [...items];
                                      updated[idx] = { ...updated[idx], hsn_sac_code: e.target.value.replace(/\D/g, "") };
                                      setItems(updated);
                                    }}
                                    className="w-28 px-2 py-1 bg-paper border border-line rounded text-xs font-mono font-normal"
                                  />
                                </label>
                              )}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>

                    {/* Total summary bar */}
                    <div className="mt-4 p-4 bg-bone-2 border border-line rounded-xl flex flex-col sm:flex-row sm:items-start justify-between gap-3">
                      <div className="text-xs text-muted">
                        Total investment calculated for quotation:
                      </div>
                      <DocTaxTotals className="sm:min-w-[290px]" totals={quoteTotals} settings={taxSettings} currency={currency} onChange={patchTax} />
                    </div>
                  </div>
                </div>
              )}

              {/* TAB 3: PAYMENT SCHEDULE & TIMELINE */}
              {activeTab === "schedule" && (
                <div className="space-y-6 animate-fade-in">
                  {/* Payment Schedule */}
                  <div>
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 mb-2.5">
                      <div>
                        <h3 className="text-xs font-bold uppercase tracking-wider text-emerald-700">Payment Milestones</h3>
                        <p className="text-xs text-muted">Split the total investment into advance and completion milestones.</p>
                      </div>
                      <div className="flex flex-wrap items-center gap-2 shrink-0">
                        <button
                          type="button"
                          onClick={applyAutoPaymentSplit}
                          className="px-2.5 py-1.5 text-xs font-medium bg-emerald-50 hover:bg-emerald-100 text-emerald-800 border border-emerald-200 rounded-md transition-colors whitespace-nowrap"
                        >
                          Auto 50% / 50% Split
                        </button>
                        <button
                          type="button"
                          onClick={() => setPaymentSchedule([...paymentSchedule, { milestone: "", amount: 0 }])}
                          className="px-2.5 py-1.5 text-xs font-medium bg-bone hover:bg-bone-2 text-ink border border-line rounded-md transition-colors flex items-center gap-1 whitespace-nowrap"
                        >
                          <Plus className="w-3 h-3" /> Add Milestone
                        </button>
                      </div>
                    </div>

                    <div className="space-y-2">
                      {paymentSchedule.map((p, idx) => (
                        <div key={idx} className="flex flex-col sm:flex-row gap-2 sm:items-center bg-bone p-2.5 rounded-lg border border-line">
                          <input
                            type="text"
                            value={p.milestone}
                            onChange={(e) => {
                              const updated = [...paymentSchedule];
                              updated[idx].milestone = e.target.value;
                              setPaymentSchedule(updated);
                            }}
                            placeholder="e.g. 50% Advance — on confirmation..."
                            className="w-full sm:flex-1 min-w-0 px-2.5 py-1.5 sm:py-1 bg-paper border border-line rounded text-xs outline-none focus:border-ink"
                          />
                          <div className="flex items-center gap-2 justify-between sm:justify-end">
                            <div className="flex-1 sm:w-32 sm:flex-none">
                              <input
                                type="number"
                                step="0.01"
                                value={p.amount}
                                onChange={(e) => {
                                  const updated = [...paymentSchedule];
                                  updated[idx].amount = parseFloat(e.target.value) || 0;
                                  setPaymentSchedule(updated);
                                }}
                                placeholder={`Amount (${currency})`}
                                className="w-full px-2 py-1.5 sm:py-1 bg-paper border border-line rounded text-xs font-semibold text-right outline-none focus:border-ink"
                              />
                            </div>
                            <button
                              type="button"
                              onClick={() => setPaymentSchedule(paymentSchedule.filter((_, i) => i !== idx))}
                              className="text-muted hover:text-red-600 p-1 transition-colors shrink-0"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Project Timeline */}
                  <div>
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-2.5">
                      <div>
                        <h3 className="text-xs font-bold uppercase tracking-wider text-emerald-700">Project Delivery Timeline</h3>
                        <p className="text-xs text-muted">Weekly or phase-based execution deliverables for Page 2.</p>
                      </div>
                      <button
                        type="button"
                        onClick={() => setTimeline([...timeline, { phase: `Week ${timeline.length + 1}`, description: "" }])}
                        className="px-2.5 py-1.5 text-xs font-medium bg-bone hover:bg-bone-2 text-ink border border-line rounded-md transition-colors flex items-center gap-1 whitespace-nowrap self-start sm:self-auto"
                      >
                        <Plus className="w-3 h-3" /> Add Timeline Phase
                      </button>
                    </div>

                    <div className="space-y-2">
                      {timeline.map((t, idx) => (
                        <div key={idx} className="flex flex-col sm:flex-row gap-2 sm:items-start bg-bone p-2.5 rounded-lg border border-line">
                          <div className="flex items-center gap-2 sm:w-28 shrink-0">
                            <input
                              type="text"
                              value={t.phase}
                              onChange={(e) => {
                                const updated = [...timeline];
                                updated[idx].phase = e.target.value;
                                setTimeline(updated);
                              }}
                              placeholder="Week 1"
                              className="w-full px-2 py-1.5 sm:py-1 bg-paper border border-line rounded text-xs font-bold outline-none focus:border-ink"
                            />
                            <button
                              type="button"
                              onClick={() => setTimeline(timeline.filter((_, i) => i !== idx))}
                              className="text-muted hover:text-red-600 p-1 transition-colors sm:hidden shrink-0"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          </div>
                          <input
                            type="text"
                            value={t.description}
                            onChange={(e) => {
                              const updated = [...timeline];
                              updated[idx].description = e.target.value;
                              setTimeline(updated);
                            }}
                            placeholder="Deliverables for this phase..."
                            className="w-full sm:flex-1 min-w-0 px-2.5 py-1.5 sm:py-1 bg-paper border border-line rounded text-xs outline-none focus:border-ink"
                          />
                          <button
                            type="button"
                            onClick={() => setTimeline(timeline.filter((_, i) => i !== idx))}
                            className="hidden sm:block text-muted hover:text-red-600 p-1 transition-colors shrink-0"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}

              {/* TAB 4: RESPONSIBILITIES, EXCLUSIONS & TERMS */}
              {activeTab === "terms" && (
                <div className="space-y-6 animate-fade-in">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    {/* Client Responsibilities */}
                    <div>
                      <div className="flex items-center justify-between mb-1.5">
                        <label className="text-xs font-bold uppercase tracking-wider text-emerald-700">Client Responsibilities</label>
                        <button
                          type="button"
                          onClick={() => setClientResponsibilities([...clientResponsibilities, ""])}
                          className="text-[11px] text-emerald-700 hover:underline flex items-center gap-0.5"
                        >
                          <Plus className="w-3 h-3" /> Add Item
                        </button>
                      </div>
                      <div className="space-y-1.5">
                        {clientResponsibilities.map((r, idx) => (
                          <div key={idx} className="flex items-center gap-1.5">
                            <span className="text-muted text-xs">•</span>
                            <input
                              type="text"
                              value={r}
                              onChange={(e) => {
                                const updated = [...clientResponsibilities];
                                updated[idx] = e.target.value;
                                setClientResponsibilities(updated);
                              }}
                              placeholder="e.g. Access to Instagram / Meta Business Manager..."
                              className="flex-1 px-2 py-1 bg-bone border border-line rounded text-xs outline-none focus:border-ink"
                            />
                            <button
                              type="button"
                              onClick={() => setClientResponsibilities(clientResponsibilities.filter((_, i) => i !== idx))}
                              className="text-muted hover:text-red-600 p-0.5"
                            >
                              <X className="w-3 h-3" />
                            </button>
                          </div>
                        ))}
                      </div>
                    </div>

                    {/* Exclusions */}
                    <div>
                      <div className="flex items-center justify-between mb-1.5">
                        <label className="text-xs font-bold uppercase tracking-wider text-emerald-700">Scope Exclusions</label>
                        <button
                          type="button"
                          onClick={() => setExclusions([...exclusions, ""])}
                          className="text-[11px] text-emerald-700 hover:underline flex items-center gap-0.5"
                        >
                          <Plus className="w-3 h-3" /> Add Item
                        </button>
                      </div>
                      <div className="space-y-1.5">
                        {exclusions.map((e, idx) => (
                          <div key={idx} className="flex items-center gap-1.5">
                            <span className="text-muted text-xs">•</span>
                            <input
                              type="text"
                              value={e}
                              onChange={(e) => {
                                const updated = [...exclusions];
                                updated[idx] = e.target.value;
                                setExclusions(updated);
                              }}
                              placeholder="e.g. Meta ad spend (paid directly to Meta)..."
                              className="flex-1 px-2 py-1 bg-bone border border-line rounded text-xs outline-none focus:border-ink"
                            />
                            <button
                              type="button"
                              onClick={() => setExclusions(exclusions.filter((_, i) => i !== idx))}
                              className="text-muted hover:text-red-600 p-0.5"
                            >
                              <X className="w-3 h-3" />
                            </button>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>

                  {/* Terms & Conditions */}
                  <div>
                    <div className="flex items-center justify-between mb-1.5">
                      <label className="text-xs font-bold uppercase tracking-wider text-emerald-700">Contract Terms &amp; Conditions</label>
                      <button
                        type="button"
                        onClick={() => setTermsConditions([...termsConditions, ""])}
                        className="text-[11px] text-emerald-700 hover:underline flex items-center gap-0.5"
                      >
                        <Plus className="w-3 h-3" /> Add Term
                      </button>
                    </div>
                    <div className="space-y-1.5">
                      {termsConditions.map((tc, idx) => (
                        <div key={idx} className="flex items-center gap-1.5">
                          <span className="text-muted text-xs">•</span>
                          <input
                            type="text"
                            value={tc}
                            onChange={(e) => {
                              const updated = [...termsConditions];
                              updated[idx] = e.target.value;
                              setTermsConditions(updated);
                            }}
                            placeholder="e.g. A 50% advance payment is required to commence..."
                            className="flex-1 px-2.5 py-1 bg-bone border border-line rounded text-xs outline-none focus:border-ink"
                          />
                          <button
                            type="button"
                            onClick={() => setTermsConditions(termsConditions.filter((_, i) => i !== idx))}
                            className="text-muted hover:text-red-600 p-0.5"
                          >
                            <X className="w-3 h-3" />
                          </button>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}

              {/* Modal Footer Controls */}
              <div className="pt-4 border-t border-line flex flex-col sm:flex-row items-center justify-between gap-3">
                <div className="text-xs text-muted">
                  {editQuoteId ? "Editing existing SOW" : "New proposal document"}
                </div>
                <div className="flex items-center gap-2.5 w-full sm:w-auto">
                  <button
                    type="button"
                    onClick={() => setIsModalOpen(false)}
                    className="px-4 py-2 border border-line rounded-lg text-xs font-semibold text-muted hover:text-ink hover:bg-bone transition-colors w-full sm:w-auto"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={createMutation.isPending || updateMutation.isPending || quoteNumberCheck.isDuplicate || isQuoteNumberMissing}
                    className="px-5 py-2 bg-[#55B334] hover:bg-[#499e2b] text-white rounded-lg text-xs font-bold shadow-sm transition-all flex items-center justify-center gap-1.5 w-full sm:w-auto disabled:opacity-50"
                  >
                    {(createMutation.isPending || updateMutation.isPending) && (
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    )}
                    {editQuoteId ? "Save Quotation Changes" : "Generate & Save SOW Quotation"}
                  </button>
                </div>
              </div>
            </form>
          </div>
        </div>
      )}
      {/* Save Template Modal */}
      {isSaveTemplateModalOpen && (
        <div className="fixed inset-0 z-[70] flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm animate-fade-in">
          <div className="bg-paper border border-line rounded-2xl shadow-2xl max-w-md w-full p-6 space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <BookmarkPlus className="w-5 h-5 text-emerald-700" />
                <h3 className="text-base font-bold text-ink">Save as Reusable Template</h3>
              </div>
              <button
                type="button"
                onClick={() => setIsSaveTemplateModalOpen(false)}
                className="text-muted hover:text-ink p-1 rounded-lg hover:bg-bone-2 transition-colors"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <p className="text-xs text-muted">
              Save current deliverables ({items.length} items), timeline, milestones, terms, and exclusions as a preset template for {company?.name || "your company"}.
            </p>

            <div className="space-y-3">
              <div>
                <label className="block text-xs font-bold text-ink uppercase tracking-wider mb-1">
                  Template Name *
                </label>
                <input
                  type="text"
                  value={templateSaveName}
                  onChange={(e) => setTemplateSaveName(e.target.value)}
                  placeholder="e.g. Standard Retainer, Supply Contract, Video Production"
                  className="w-full px-3 py-2 text-sm bg-bone border border-line rounded-lg focus:outline-none focus:border-emerald-600"
                  autoFocus
                />
              </div>

              <label className="flex items-start gap-2 cursor-pointer pt-1">
                <input
                  type="checkbox"
                  checked={templateSaveDefault}
                  onChange={(e) => setTemplateSaveDefault(e.target.checked)}
                  className="mt-0.5 rounded border-line text-emerald-600 focus:ring-emerald-500"
                />
                <span className="text-xs text-ink">
                  <span className="font-semibold">Set as company default template</span>
                  <span className="block text-muted text-[11px]">
                    Automatically pre-fills when creating new quotations from leads or deals.
                  </span>
                </span>
              </label>
            </div>

            <div className="flex items-center justify-end gap-2 pt-2 border-t border-line">
              <button
                type="button"
                onClick={() => setIsSaveTemplateModalOpen(false)}
                className="px-4 py-2 text-xs font-semibold rounded-lg border border-line text-muted hover:text-ink hover:bg-bone transition-colors"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleSaveCurrentAsTemplate}
                disabled={createTemplateMutation.isPending || !templateSaveName.trim()}
                className="px-4 py-2 text-xs font-bold rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white shadow transition-colors flex items-center gap-1.5 disabled:opacity-50"
              >
                {createTemplateMutation.isPending ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    Saving...
                  </>
                ) : (
                  <>
                    <Check className="w-3.5 h-3.5" />
                    Save Template
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

export default function QuotesPage() {
  return (
    <Suspense fallback={<div className="p-8 text-muted text-sm">Loading quotations...</div>}>
      <QuotesPageContent />
    </Suspense>
  );
}
