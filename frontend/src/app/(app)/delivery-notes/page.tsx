"use client";

import { Suspense, useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Check, CheckCircle2, Clock, Copy, Download, Edit2, ExternalLink, Loader2, Package, Plus, Search, Trash2, Truck, X,
} from "lucide-react";
import { toast } from "sonner";
import {
  useCreateDeliveryNote,
  useCustomerPage,
  useDeleteDeliveryNote,
  useDeliveryNoteNumberAvailability,
  useDeliveryNotes,
  useInvoices,
  useOrders,
  useQuotes,
  useUnits,
  useUpdateDeliveryNote,
} from "@/lib/queries";
import type { DeliveryNote, DeliveryNoteItem } from "@/lib/types";
import { EmptyState } from "@/components/empty-state";
import { SkeletonTable } from "@/components/skeleton-table";

const STATUS_META: Record<string, { label: string; badge: string }> = {
  draft: { label: "Draft", badge: "bg-stone-100 text-stone-700 border-stone-200" },
  dispatched: { label: "Dispatched", badge: "bg-blue-50 text-blue-700 border-blue-200" },
  in_transit: { label: "In Transit", badge: "bg-amber-50 text-amber-700 border-amber-200" },
  delivered: { label: "Delivered", badge: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  cancelled: { label: "Cancelled", badge: "bg-red-50 text-red-700 border-red-200" },
};

const todayIso = () => new Date().toISOString().split("T")[0];

const emptyItem = (): DeliveryNoteItem => ({
  product: null,
  name: "",
  description: "",
  quantity: 1,
  unit: "",
  remarks: "",
});

function DeliveryNotesContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const sourceParam = searchParams.get("source");
  const sourceIdParam = searchParams.get("id");

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const { data: dnData, isLoading } = useDeliveryNotes({
    limit: 100,
    ...(search.trim() ? { search: search.trim() } : {}),
    ...(statusFilter ? { status: statusFilter } : {}),
  });
  const deliveryNotes = (dnData?.results || []) as DeliveryNote[];

  const { data: customersData } = useCustomerPage({ limit: 200 });
  const customers = customersData?.results || [];
  const { data: invoicesData } = useInvoices({ limit: 100 });
  const invoices = invoicesData?.results || [];
  const { data: quotesData } = useQuotes({ limit: 100 });
  const quotes = quotesData?.results || [];
  const { data: ordersData } = useOrders({ limit: 100 });
  const orders = ordersData?.results || [];
  const { data: unitsData } = useUnits();
  const units = (Array.isArray(unitsData) ? unitsData : (unitsData as any)?.results) || [];

  const createMut = useCreateDeliveryNote();
  const updateMut = useUpdateDeliveryNote();
  const deleteMut = useDeleteDeliveryNote();

  const [modalOpen, setModalOpen] = useState(false);
  const [editingNote, setEditingNote] = useState<DeliveryNote | null>(null);
  const [deleteId, setDeleteId] = useState<number | null>(null);
  const [copiedToken, setCopiedToken] = useState<string | null>(null);
  const [handledDeepLink, setHandledDeepLink] = useState<string>("");

  const [sourceType, setSourceType] = useState<"" | "invoice" | "quote" | "order">("");
  const [sourceId, setSourceId] = useState<string>("");

  const [form, setForm] = useState({
    delivery_note_number: "",
    customer: "",
    customer_name: "",
    customer_email: "",
    customer_phone: "",
    reference_number: "",
    delivery_date: todayIso(),
    delivery_address: "",
    status: "draft",
    driver_name: "",
    vehicle_number: "",
    delivered_by_name: "",
    received_by_name: "",
    notes: "",
    terms: "",
  });
  const [items, setItems] = useState<DeliveryNoteItem[]>([emptyItem()]);

  const trimmedNumber = form.delivery_note_number.trim();
  const { data: numberCheck, isFetching: checkingNumber } = useDeliveryNoteNumberAvailability(
    trimmedNumber,
    editingNote?.id ?? null
  );
  const numberTaken = Boolean(trimmedNumber && numberCheck?.exists);

  const resetModal = () => {
    setEditingNote(null);
    setSourceType("");
    setSourceId("");
    setForm({
      delivery_note_number: "",
      customer: "",
      customer_name: "",
      customer_email: "",
      customer_phone: "",
      reference_number: "",
      delivery_date: todayIso(),
      delivery_address: "",
      status: "draft",
      driver_name: "",
      vehicle_number: "",
      delivered_by_name: "",
      received_by_name: "",
      notes: "",
      terms: "",
    });
    setItems([emptyItem()]);
  };

  const populateFromSource = (type: "invoice" | "quote" | "order", idNum: number) => {
    let src: any = null;
    if (type === "invoice") src = invoices.find((i: any) => i.id === idNum);
    if (type === "quote") src = quotes.find((q: any) => q.id === idNum);
    if (type === "order") src = orders.find((o: any) => o.id === idNum);
    if (!src) return false;

    const custId = src.customer ? String(src.customer) : "";
    const matchedCust = custId ? customers.find((c: any) => String(c.id) === custId) : null;
    const custAddr = matchedCust?.custom_data?.address || src.customer_details?.custom_data?.address || src.client_address || "";
    const custName = matchedCust?.name || src.customer_details?.name || src.customer_name || src.client_name || "";
    const custEmail = matchedCust?.email || src.customer_details?.email || src.client_email || "";
    const custPhone = matchedCust?.phone || src.customer_details?.phone || src.client_phone || "";
    const refNo = type === "invoice" ? src.invoice_number : type === "quote" ? src.quote_number : src.order_number;

    setSourceType(type);
    setSourceId(String(idNum));
    setForm((prev) => ({
      ...prev,
      customer: custId,
      customer_name: custName,
      customer_email: custEmail,
      customer_phone: custPhone,
      reference_number: refNo || prev.reference_number,
      delivery_address: custAddr || prev.delivery_address,
    }));

    const mappedItems: DeliveryNoteItem[] = (src.items || []).map((it: any) => ({
      product: it.product ?? null,
      name: it.name || "",
      description: it.description || "",
      quantity: it.quantity ?? 1,
      unit: it.unit || "",
      remarks: "",
    }));
    setItems(mappedItems.length > 0 ? mappedItems : [emptyItem()]);
    return true;
  };

  // Handle deep-linking from Invoices / Quotes / Orders: /delivery-notes?source=invoice&id=123
  useEffect(() => {
    if (!sourceParam || !sourceIdParam) return;
    const key = `${sourceParam}:${sourceIdParam}`;
    if (handledDeepLink === key) return;
    const idNum = Number(sourceIdParam);
    if (!Number.isFinite(idNum)) return;
    if (sourceParam === "invoice" || sourceParam === "quote" || sourceParam === "order") {
      const ok = populateFromSource(sourceParam, idNum);
      if (ok) {
        setEditingNote(null);
        setModalOpen(true);
        setHandledDeepLink(key);
        router.replace("/delivery-notes");
      }
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sourceParam, sourceIdParam, invoices, quotes, orders, customers, handledDeepLink]);

  const handleOpenCreate = () => {
    resetModal();
    setModalOpen(true);
  };

  const handleOpenEdit = (dn: DeliveryNote) => {
    setEditingNote(dn);
    setSourceType(dn.source_info?.type || "");
    setSourceId(dn.source_info?.id ? String(dn.source_info.id) : "");
    setForm({
      delivery_note_number: dn.delivery_note_number || "",
      customer: dn.customer ? String(dn.customer) : "",
      customer_name: dn.customer_name || dn.customer_details?.name || "",
      customer_email: dn.customer_email || dn.customer_details?.email || "",
      customer_phone: dn.customer_phone || dn.customer_details?.phone || "",
      reference_number: dn.reference_number || "",
      delivery_date: dn.delivery_date || todayIso(),
      delivery_address: dn.delivery_address || "",
      status: dn.status || "draft",
      driver_name: dn.driver_name || "",
      vehicle_number: dn.vehicle_number || "",
      delivered_by_name: dn.delivered_by_name || "",
      received_by_name: dn.received_by_name || "",
      notes: dn.notes || "",
      terms: dn.terms || "",
    });
    setItems(
      dn.items && dn.items.length > 0
        ? dn.items.map((it) => ({
            product: it.product ?? null,
            name: it.name,
            description: it.description || "",
            quantity: it.quantity,
            unit: it.unit || "",
            remarks: it.remarks || "",
          }))
        : [emptyItem()]
    );
    setModalOpen(true);
  };

  const handleCustomerPick = (custId: string) => {
    const c = customers.find((x: any) => String(x.id) === custId);
    setForm((prev) => ({
      ...prev,
      customer: custId,
      customer_name: c ? c.name : prev.customer_name,
      customer_email: c ? c.email || "" : prev.customer_email,
      customer_phone: c ? c.phone || "" : prev.customer_phone,
      delivery_address: c?.custom_data?.address || prev.delivery_address,
    }));
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (numberTaken) {
      toast.error(`Delivery note number '${trimmedNumber}' already exists.`);
      return;
    }
    if (editingNote && !trimmedNumber) {
      toast.error("Delivery note number cannot be empty.");
      return;
    }
    const cleanItems = items
      .filter((it) => it.name.trim())
      .map((it) => ({
        ...(it.product ? { product: it.product } : {}),
        name: it.name.trim(),
        description: it.description || "",
        quantity: Number(it.quantity) || 1,
        unit: it.unit || "",
        remarks: it.remarks || "",
      }));
    if (cleanItems.length === 0) {
      toast.error("Add at least one item to the delivery note.");
      return;
    }

    const payload: any = {
      ...(trimmedNumber ? { delivery_note_number: trimmedNumber } : {}),
      customer: form.customer ? Number(form.customer) : null,
      customer_name: form.customer_name.trim(),
      customer_email: form.customer_email.trim(),
      customer_phone: form.customer_phone.trim(),
      reference_number: form.reference_number.trim(),
      delivery_date: form.delivery_date || todayIso(),
      delivery_address: form.delivery_address.trim(),
      status: form.status,
      driver_name: form.driver_name.trim(),
      vehicle_number: form.vehicle_number.trim(),
      delivered_by_name: form.delivered_by_name.trim(),
      received_by_name: form.received_by_name.trim(),
      notes: form.notes.trim(),
      terms: form.terms.trim(),
      items: cleanItems,
      ...(sourceType === "invoice" && sourceId ? { source_invoice: Number(sourceId) } : {}),
      ...(sourceType === "quote" && sourceId ? { source_quote: Number(sourceId) } : {}),
      ...(sourceType === "order" && sourceId ? { source_order: Number(sourceId) } : {}),
    };

    if (editingNote) {
      updateMut.mutate(
        { id: editingNote.id, payload },
        {
          onSuccess: () => {
            toast.success("Delivery Note updated");
            setModalOpen(false);
            resetModal();
          },
          onError: (err: any) => {
            const msg = err?.response?.data?.delivery_note_number?.[0] || err?.response?.data?.detail || "Failed to update Delivery Note.";
            toast.error(msg);
          },
        }
      );
    } else {
      createMut.mutate(payload, {
        onSuccess: (created) => {
          toast.success(`Delivery Note ${created.delivery_note_number} created`);
          setModalOpen(false);
          resetModal();
        },
        onError: (err: any) => {
          const msg = err?.response?.data?.delivery_note_number?.[0] || err?.response?.data?.detail || "Failed to create Delivery Note.";
          toast.error(msg);
        },
      });
    }
  };

  const copyPublicLink = (token: string) => {
    const url = `${window.location.origin}/public/delivery-note/${token}`;
    navigator.clipboard.writeText(url);
    setCopiedToken(token);
    toast.success("Delivery note link copied");
    setTimeout(() => setCopiedToken(null), 2000);
  };

  const stats = useMemo(() => {
    return {
      total: deliveryNotes.length,
      draft: deliveryNotes.filter((d) => d.status === "draft").length,
      active: deliveryNotes.filter((d) => d.status === "dispatched" || d.status === "in_transit").length,
      delivered: deliveryNotes.filter((d) => d.status === "delivered").length,
    };
  }, [deliveryNotes]);

  const sourceOptions = useMemo(() => {
    if (sourceType === "invoice") return invoices.map((i: any) => ({ id: i.id, label: `${i.invoice_number} — ${i.customer_details?.name || "Customer"}` }));
    if (sourceType === "quote") return quotes.map((q: any) => ({ id: q.id, label: `${q.quote_number} — ${q.customer_details?.name || q.client_name || q.title}` }));
    if (sourceType === "order") return orders.map((o: any) => ({ id: o.id, label: `${o.order_number} — ${o.customer_name || "Client"}` }));
    return [];
  }, [sourceType, invoices, quotes, orders]);

  return (
    <div className="p-4 sm:p-8 pb-24 sm:pb-8 w-full min-w-0 max-w-7xl mx-auto space-y-6 sm:space-y-8 animate-fade-in">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-2xl sm:text-3xl font-serif text-ink tracking-tight">Delivery Notes</h1>
          <p className="text-sm text-muted mt-1">
            Create, print, and track customer delivery notes generated from Invoices, Quotes, or Orders.
          </p>
        </div>
        <button
          onClick={handleOpenCreate}
          className="inline-flex items-center justify-center gap-2 bg-ink text-paper hover:opacity-90 font-medium px-4 py-2.5 rounded-lg text-sm transition-all shadow-sm w-full sm:w-auto shrink-0"
        >
          <Plus className="w-4 h-4" />
          New Delivery Note
        </button>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
        <div className="bg-paper border border-line rounded-xl p-3.5 sm:p-4 shadow-sm min-w-0">
          <div className="flex items-center justify-between gap-1 text-[11px] sm:text-xs uppercase tracking-wider text-muted font-medium">
            <span className="truncate">Total Notes</span> <Truck className="w-4 h-4 text-muted shrink-0" />
          </div>
          <div className="text-xl sm:text-2xl font-serif text-ink mt-2 tabular-nums">{stats.total}</div>
        </div>
        <div className="bg-paper border border-line rounded-xl p-3.5 sm:p-4 shadow-sm min-w-0">
          <div className="flex items-center justify-between gap-1 text-[11px] sm:text-xs uppercase tracking-wider text-muted font-medium">
            <span className="truncate">Draft</span> <Clock className="w-4 h-4 text-stone-500 shrink-0" />
          </div>
          <div className="text-xl sm:text-2xl font-serif text-ink mt-2 tabular-nums">{stats.draft}</div>
        </div>
        <div className="bg-paper border border-line rounded-xl p-3.5 sm:p-4 shadow-sm min-w-0">
          <div className="flex items-center justify-between gap-1 text-[11px] sm:text-xs uppercase tracking-wider text-muted font-medium">
            <span className="truncate">In Transit</span> <Package className="w-4 h-4 text-blue-600 shrink-0" />
          </div>
          <div className="text-xl sm:text-2xl font-serif text-ink mt-2 tabular-nums">{stats.active}</div>
        </div>
        <div className="bg-paper border border-line rounded-xl p-3.5 sm:p-4 shadow-sm min-w-0">
          <div className="flex items-center justify-between gap-1 text-[11px] sm:text-xs uppercase tracking-wider text-muted font-medium">
            <span className="truncate">Delivered</span> <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
          </div>
          <div className="text-xl sm:text-2xl font-serif text-ink mt-2 tabular-nums">{stats.delivered}</div>
        </div>
      </div>

      {/* Filters + Table */}
      <div className="bg-paper border border-line rounded-xl shadow-sm overflow-hidden min-w-0">
        <div className="p-3.5 sm:p-4 border-b border-line bg-bone flex flex-col sm:flex-row gap-3 sm:items-center justify-between">
          <div className="relative w-full sm:flex-1 sm:max-w-sm min-w-0">
            <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search DN #, reference #, or customer..."
              className="w-full bg-paper border border-line rounded-lg pl-9 pr-3 py-2 text-sm text-ink outline-none focus:border-ink"
            />
          </div>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="w-full sm:w-auto bg-paper border border-line rounded-lg px-3 py-2 text-sm text-ink outline-none focus:border-ink"
          >
            <option value="">All Statuses</option>
            {Object.entries(STATUS_META).map(([k, v]) => (
              <option key={k} value={k}>{v.label}</option>
            ))}
          </select>
        </div>

        {isLoading ? (
          <div className="p-4 sm:p-6 w-full min-w-0 overflow-hidden"><SkeletonTable rows={5} columns={6} /></div>
        ) : deliveryNotes.length === 0 ? (
          <div className="pb-12 text-center">
            <EmptyState
              icon={Truck}
              title="No delivery notes yet"
              description="Create a standalone delivery note or generate one directly from an Invoice, Quote, or Order."
              className="pb-4"
            />
            <button
              onClick={handleOpenCreate}
              className="inline-flex items-center gap-2 bg-ink text-paper px-4 py-2 rounded-lg text-sm font-medium"
            >
              <Plus className="w-4 h-4" /> Create Delivery Note
            </button>
          </div>
        ) : (
          <>
            {/* Mobile cards */}
            <div className="md:hidden divide-y divide-line">
              {deliveryNotes.map((dn) => {
                const st = STATUS_META[dn.status] ?? STATUS_META.draft;
                const addr = dn.delivery_address || dn.customer_details?.custom_data?.address;
                const itemCount = dn.items?.length || 0;
                return (
                  <div key={dn.id} className="p-4 space-y-3">
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="font-mono text-sm font-semibold text-ink truncate">
                          {dn.delivery_note_number}
                        </div>
                        <div className="text-xs text-muted mt-0.5 truncate">
                          {dn.reference_number ? `Ref: ${dn.reference_number}` : "No reference"}
                        </div>
                      </div>
                      <select
                        value={dn.status}
                        onChange={(e) =>
                          updateMut.mutate(
                            { id: dn.id, payload: { status: e.target.value } },
                            { onSuccess: () => toast.success("Status updated") }
                          )
                        }
                        className={`text-xs font-medium px-2.5 py-1 rounded-full border outline-none cursor-pointer shrink-0 ${st.badge}`}
                      >
                        {Object.entries(STATUS_META).map(([k, v]) => (
                          <option key={k} value={k} className="bg-paper text-ink">{v.label}</option>
                        ))}
                      </select>
                    </div>

                    <div className="min-w-0">
                      <div className="font-medium text-sm text-ink truncate">
                        {dn.customer_name || dn.customer_details?.name || "—"}
                      </div>
                      <div className="text-xs text-muted line-clamp-2 mt-0.5">
                        {addr || "No delivery address"}
                      </div>
                    </div>

                    <div className="flex items-center justify-between gap-2 text-xs text-muted">
                      <span className="tabular-nums">{dn.delivery_date}</span>
                      <span>{itemCount} item{itemCount !== 1 ? "s" : ""}</span>
                    </div>

                    <div className="flex items-center justify-end gap-1.5 pt-2 border-t border-line/60 flex-wrap">
                      <button
                        onClick={() => window.open(`/public/delivery-note/${dn.public_token}?print=true`, "_blank")}
                        className="p-2 text-ink hover:bg-bone-2 rounded-md border border-line transition-colors"
                        title="Print / Download PDF"
                      >
                        <Download className="w-4 h-4" />
                      </button>
                      <button
                        onClick={() => window.open(`/public/delivery-note/${dn.public_token}`, "_blank")}
                        className="p-2 text-ink hover:bg-bone-2 rounded-md border border-line transition-colors"
                        title="Open Public / Sign Link"
                      >
                        <ExternalLink className="w-4 h-4" />
                      </button>
                      <button
                        onClick={() => copyPublicLink(dn.public_token)}
                        className="p-2 text-ink hover:bg-bone-2 rounded-md border border-line transition-colors"
                        title="Copy Share Link"
                      >
                        {copiedToken === dn.public_token ? <Check className="w-4 h-4 text-emerald-600" /> : <Copy className="w-4 h-4" />}
                      </button>
                      <button
                        onClick={() => handleOpenEdit(dn)}
                        className="p-2 text-ink hover:bg-bone-2 rounded-md border border-line transition-colors"
                        title="Edit Delivery Note"
                      >
                        <Edit2 className="w-4 h-4" />
                      </button>
                      <button
                        onClick={() => setDeleteId(dn.id)}
                        className="p-2 text-red-600 hover:bg-red-50 rounded-md border border-line transition-colors"
                        title="Delete"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Desktop table */}
            <div className="hidden md:block overflow-x-auto">
              <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-line bg-bone/60 text-[11px] uppercase tracking-wider text-muted">
                  <th className="py-3.5 px-5 font-semibold">DN # & Reference</th>
                  <th className="py-3.5 px-5 font-semibold">Customer & Address</th>
                  <th className="py-3.5 px-5 font-semibold">Delivery Date</th>
                  <th className="py-3.5 px-5 font-semibold">Items</th>
                  <th className="py-3.5 px-5 font-semibold">Status</th>
                  <th className="py-3.5 px-5 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {deliveryNotes.map((dn) => {
                  const st = STATUS_META[dn.status] ?? STATUS_META.draft;
                  return (
                    <tr key={dn.id} className="hover:bg-bone/30 transition-colors">
                      <td className="py-4 px-5">
                        <div className="font-mono text-sm font-semibold text-ink">{dn.delivery_note_number}</div>
                        <div className="text-xs text-muted mt-0.5">
                          {dn.reference_number ? `Ref: ${dn.reference_number}` : "No reference"}
                        </div>
                      </td>
                      <td className="py-4 px-5">
                        <div className="font-medium text-ink">{dn.customer_name || dn.customer_details?.name || "—"}</div>
                        <div className="text-xs text-muted line-clamp-1 max-w-[260px]">
                          {dn.delivery_address || dn.customer_details?.custom_data?.address || "No delivery address"}
                        </div>
                      </td>
                      <td className="py-4 px-5 text-sm text-ink tabular-nums whitespace-nowrap">
                        {dn.delivery_date}
                      </td>
                      <td className="py-4 px-5 text-sm text-muted whitespace-nowrap">
                        {dn.items?.length || 0} item{(dn.items?.length || 0) !== 1 ? "s" : ""}
                      </td>
                      <td className="py-4 px-5">
                        <select
                          value={dn.status}
                          onChange={(e) =>
                            updateMut.mutate(
                              { id: dn.id, payload: { status: e.target.value } },
                              { onSuccess: () => toast.success("Status updated") }
                            )
                          }
                          className={`text-xs font-medium px-2.5 py-1 rounded-full border outline-none cursor-pointer ${st.badge}`}
                        >
                          {Object.entries(STATUS_META).map(([k, v]) => (
                            <option key={k} value={k} className="bg-paper text-ink">{v.label}</option>
                          ))}
                        </select>
                      </td>
                      <td className="py-4 px-5 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            onClick={() => window.open(`/public/delivery-note/${dn.public_token}?print=true`, "_blank")}
                            className="p-2 text-ink hover:bg-bone-2 rounded-md border border-line transition-colors"
                            title="Print / Download PDF"
                          >
                            <Download className="w-4 h-4" />
                          </button>
                          <button
                            onClick={() => window.open(`/public/delivery-note/${dn.public_token}`, "_blank")}
                            className="p-2 text-ink hover:bg-bone-2 rounded-md border border-line transition-colors"
                            title="Open Public / Sign Link"
                          >
                            <ExternalLink className="w-4 h-4" />
                          </button>
                          <button
                            onClick={() => copyPublicLink(dn.public_token)}
                            className="p-2 text-ink hover:bg-bone-2 rounded-md border border-line transition-colors"
                            title="Copy Share Link"
                          >
                            {copiedToken === dn.public_token ? <Check className="w-4 h-4 text-emerald-600" /> : <Copy className="w-4 h-4" />}
                          </button>
                          <button
                            onClick={() => handleOpenEdit(dn)}
                            className="p-2 text-ink hover:bg-bone-2 rounded-md border border-line transition-colors"
                            title="Edit Delivery Note"
                          >
                            <Edit2 className="w-4 h-4" />
                          </button>
                          <button
                            onClick={() => setDeleteId(dn.id)}
                            className="p-2 text-red-600 hover:bg-red-50 rounded-md border border-line transition-colors"
                            title="Delete"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            </div>
          </>
        )}
      </div>

      {/* Create / Edit Modal */}
      {modalOpen && (
        <div className="fixed inset-0 z-[70] flex items-center justify-center p-2.5 sm:p-4 bg-black/50 backdrop-blur-sm">
          <div className="bg-paper border border-line rounded-xl shadow-2xl w-full max-w-3xl max-h-[94dvh] sm:max-h-[90vh] flex flex-col overflow-hidden min-w-0">
            <div className="px-4 sm:px-6 py-3.5 sm:py-4 border-b border-line bg-bone flex items-start sm:items-center justify-between gap-3 shrink-0">
              <div className="min-w-0">
                <h2 className="font-serif text-lg sm:text-xl text-ink truncate">
                  {editingNote ? `Edit ${editingNote.delivery_note_number}` : "New Delivery Note"}
                </h2>
                <p className="text-xs text-muted mt-0.5">
                  Auto-fill from an existing Invoice, Quote, or Order — or fill details manually.
                </p>
              </div>
              <button onClick={() => setModalOpen(false)} className="p-1.5 rounded-lg text-muted hover:text-ink hover:bg-bone-2 shrink-0">
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleSubmit} className="flex-1 min-h-0 overflow-y-auto p-4 sm:p-6 space-y-5">
              {/* Generate from existing doc */}
              {!editingNote && (
                <div className="rounded-lg border border-line bg-bone/50 p-4 space-y-3">
                  <div className="text-xs font-semibold uppercase tracking-wider text-muted">
                    Generate from Existing Document (Optional)
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <select
                      value={sourceType}
                      onChange={(e) => {
                        setSourceType(e.target.value as any);
                        setSourceId("");
                      }}
                      className="input bg-paper"
                    >
                      <option value="">Manual entry (no linked document)</option>
                      <option value="invoice">From Invoice</option>
                      <option value="quote">From Quote / Estimate</option>
                      <option value="order">From Order</option>
                    </select>
                    <select
                      value={sourceId}
                      disabled={!sourceType}
                      onChange={(e) => {
                        const val = e.target.value;
                        setSourceId(val);
                        if (val && sourceType) {
                          populateFromSource(sourceType, Number(val));
                        }
                      }}
                      className="input bg-paper disabled:opacity-50"
                    >
                      <option value="">Select {sourceType || "document"}...</option>
                      {sourceOptions.map((opt: any) => (
                        <option key={opt.id} value={opt.id}>{opt.label}</option>
                      ))}
                    </select>
                  </div>
                </div>
              )}

              {/* Numbers, Dates & Status */}
              <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
                <div className="sm:col-span-2">
                  <label className="label">Delivery Note #</label>
                  <input
                    type="text"
                    value={form.delivery_note_number}
                    onChange={(e) => setForm({ ...form, delivery_note_number: e.target.value })}
                    placeholder={editingNote ? "Required" : "Auto-generated (e.g. DN-00001)"}
                    className={`input ${numberTaken ? "border-red-500 focus:border-red-500" : ""}`}
                  />
                  {checkingNumber && trimmedNumber && <p className="text-[11px] text-muted mt-1">Checking availability...</p>}
                  {numberTaken && <p className="text-[11px] text-red-600 mt-1">Delivery note number already exists.</p>}
                </div>
                <div>
                  <label className="label">Delivery Date</label>
                  <input
                    type="date"
                    value={form.delivery_date}
                    onChange={(e) => setForm({ ...form, delivery_date: e.target.value })}
                    className="input"
                    required
                  />
                </div>
                <div>
                  <label className="label">Status</label>
                  <select
                    value={form.status}
                    onChange={(e) => setForm({ ...form, status: e.target.value })}
                    className="input"
                  >
                    {Object.entries(STATUS_META).map(([k, v]) => (
                      <option key={k} value={k}>{v.label}</option>
                    ))}
                  </select>
                </div>
              </div>

              {/* Customer & Reference */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="label">CRM Customer (Optional)</label>
                  <select
                    value={form.customer}
                    onChange={(e) => handleCustomerPick(e.target.value)}
                    className="input"
                  >
                    <option value="">Select existing customer...</option>
                    {customers.map((c: any) => (
                      <option key={c.id} value={c.id}>{c.name}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="label">Reference # (Invoice / Quote / Order / PO)</label>
                  <input
                    type="text"
                    value={form.reference_number}
                    onChange={(e) => setForm({ ...form, reference_number: e.target.value })}
                    placeholder="e.g. INV-00012 or PO-456"
                    className="input"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <div>
                  <label className="label">Recipient / Customer Name</label>
                  <input
                    type="text"
                    value={form.customer_name}
                    onChange={(e) => setForm({ ...form, customer_name: e.target.value })}
                    placeholder="Recipient name"
                    className="input"
                    required
                  />
                </div>
                <div>
                  <label className="label">Recipient Phone</label>
                  <input
                    type="text"
                    value={form.customer_phone}
                    onChange={(e) => setForm({ ...form, customer_phone: e.target.value })}
                    placeholder="Phone"
                    className="input"
                  />
                </div>
                <div>
                  <label className="label">Recipient Email</label>
                  <input
                    type="email"
                    value={form.customer_email}
                    onChange={(e) => setForm({ ...form, customer_email: e.target.value })}
                    placeholder="Email"
                    className="input"
                  />
                </div>
              </div>

              <div>
                <label className="label">Delivery Address</label>
                <textarea
                  rows={2}
                  value={form.delivery_address}
                  onChange={(e) => setForm({ ...form, delivery_address: e.target.value })}
                  placeholder="Full shipping / site delivery address..."
                  className="input resize-none"
                />
              </div>

              {/* Dispatch / Signatory metadata */}
              <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
                <div>
                  <label className="label">Driver / Courier</label>
                  <input
                    type="text"
                    value={form.driver_name}
                    onChange={(e) => setForm({ ...form, driver_name: e.target.value })}
                    placeholder="Driver or carrier"
                    className="input"
                  />
                </div>
                <div>
                  <label className="label">Vehicle / Tracking #</label>
                  <input
                    type="text"
                    value={form.vehicle_number}
                    onChange={(e) => setForm({ ...form, vehicle_number: e.target.value })}
                    placeholder="Plate / AWB"
                    className="input"
                  />
                </div>
                <div>
                  <label className="label">Delivered By</label>
                  <input
                    type="text"
                    value={form.delivered_by_name}
                    onChange={(e) => setForm({ ...form, delivered_by_name: e.target.value })}
                    placeholder="Staff name"
                    className="input"
                  />
                </div>
                <div>
                  <label className="label">Received By</label>
                  <input
                    type="text"
                    value={form.received_by_name}
                    onChange={(e) => setForm({ ...form, received_by_name: e.target.value })}
                    placeholder="Receiver name"
                    className="input"
                  />
                </div>
              </div>

              {/* Line Items */}
              <div className="space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold uppercase tracking-wider text-muted">Items to Deliver</span>
                  <button
                    type="button"
                    onClick={() => setItems([...items, emptyItem()])}
                    className="text-xs font-medium text-ink hover:underline inline-flex items-center gap-1"
                  >
                    <Plus className="w-3.5 h-3.5" /> Add Item
                  </button>
                </div>
                <div className="space-y-2">
                  {items.map((it, idx) => (
                    <div key={idx} className="grid grid-cols-2 sm:grid-cols-12 gap-2 p-3 rounded-lg border border-line bg-bone/30 items-start">
                      <div className="col-span-2 sm:col-span-4 space-y-1">
                        <input
                          type="text"
                          value={it.name}
                          onChange={(e) => {
                            const next = [...items];
                            next[idx] = { ...next[idx], name: e.target.value };
                            setItems(next);
                          }}
                          placeholder="Item name *"
                          className="input text-sm"
                          required
                        />
                        <input
                          type="text"
                          value={it.description || ""}
                          onChange={(e) => {
                            const next = [...items];
                            next[idx] = { ...next[idx], description: e.target.value };
                            setItems(next);
                          }}
                          placeholder="Description (optional)"
                          className="input text-xs"
                        />
                      </div>
                      <div className="sm:col-span-2">
                        <input
                          type="number"
                          min="0.01"
                          step="0.01"
                          value={it.quantity}
                          onChange={(e) => {
                            const next = [...items];
                            next[idx] = { ...next[idx], quantity: e.target.value };
                            setItems(next);
                          }}
                          placeholder="Qty"
                          className="input text-sm text-right"
                          required
                        />
                      </div>
                      <div className="sm:col-span-2">
                        <input
                          type="text"
                          list={`dn-units-${idx}`}
                          value={it.unit || ""}
                          onChange={(e) => {
                            const next = [...items];
                            next[idx] = { ...next[idx], unit: e.target.value };
                            setItems(next);
                          }}
                          placeholder="Unit"
                          className="input text-sm"
                        />
                        <datalist id={`dn-units-${idx}`}>
                          {units.map((u: any) => <option key={u.id || u.name} value={u.name} />)}
                        </datalist>
                      </div>
                      <div className="col-span-2 sm:col-span-3">
                        <input
                          type="text"
                          value={it.remarks || ""}
                          onChange={(e) => {
                            const next = [...items];
                            next[idx] = { ...next[idx], remarks: e.target.value };
                            setItems(next);
                          }}
                          placeholder="Package / remarks"
                          className="input text-sm"
                        />
                      </div>
                      <div className="col-span-2 sm:col-span-1 flex justify-end pt-1 sm:pt-2">
                        <button
                          type="button"
                          disabled={items.length <= 1}
                          onClick={() => setItems(items.filter((_, i) => i !== idx))}
                          className="text-muted hover:text-red-600 disabled:opacity-30"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="label">Notes / Handling Instructions</label>
                  <textarea
                    rows={2}
                    value={form.notes}
                    onChange={(e) => setForm({ ...form, notes: e.target.value })}
                    placeholder="e.g. Handle with care..."
                    className="input resize-none"
                  />
                </div>
                <div>
                  <label className="label">Delivery Terms</label>
                  <textarea
                    rows={2}
                    value={form.terms}
                    onChange={(e) => setForm({ ...form, terms: e.target.value })}
                    placeholder="e.g. Report shortages within 24 hours..."
                    className="input resize-none"
                  />
                </div>
              </div>

              <div className="flex flex-col-reverse sm:flex-row justify-end gap-2.5 sm:gap-3 pt-2 border-t border-line">
                <button type="button" onClick={() => setModalOpen(false)} className="btn btn-secondary w-full sm:w-auto justify-center">
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={createMut.isPending || updateMut.isPending || numberTaken}
                  className="btn btn-primary w-full sm:w-auto justify-center inline-flex items-center gap-2"
                >
                  {(createMut.isPending || updateMut.isPending) && <Loader2 className="w-4 h-4 animate-spin" />}
                  {editingNote ? "Update Delivery Note" : "Save Delivery Note"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Delete confirm */}
      {deleteId !== null && (
        <div className="fixed inset-0 z-[80] flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm">
          <div className="bg-paper border border-line rounded-xl p-6 max-w-sm w-full space-y-4 shadow-xl">
            <h3 className="font-serif text-lg text-ink">Delete Delivery Note?</h3>
            <p className="text-sm text-muted">This action cannot be undone.</p>
            <div className="flex justify-end gap-3">
              <button onClick={() => setDeleteId(null)} className="btn btn-secondary">Cancel</button>
              <button
                onClick={() =>
                  deleteMut.mutate(deleteId, {
                    onSuccess: () => { toast.success("Delivery Note deleted"); setDeleteId(null); },
                  })
                }
                className="px-4 py-2 rounded-lg bg-red-600 text-white text-sm font-medium hover:bg-red-700"
              >
                Delete
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default function DeliveryNotesPage() {
  return (
    <Suspense fallback={<div className="p-4 sm:p-8 w-full min-w-0 max-w-7xl mx-auto overflow-hidden"><SkeletonTable rows={6} columns={5} /></div>}>
      <DeliveryNotesContent />
    </Suspense>
  );
}

