"use client";

import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  AlertTriangle, Building2, CheckCircle2, FileSpreadsheet, Info, ShieldCheck, Trash2, Upload, Users,
} from "lucide-react";
import { inr, saasApi, type DataImportCommitResult, type DataImportPreviewResult, type TenantRow } from "@/lib/saas";
import { Badge, Button, Kpi, PageHeader, Panel, Select, Table, Td, Th } from "@/components/saas/ui";

export default function SaasDataImportPage() {
  const { data: tenantsData, isLoading: loadingTenants } = useQuery({
    queryKey: ["saas", "tenants-for-data-import"],
    queryFn: () => saasApi.tenants({ page_size: 200 }),
  });

  const tenants = tenantsData?.results || [];
  const brandlumeoMatches = useMemo(() => {
    const matches = tenants.filter((t: TenantRow) => t.name.toLowerCase().includes("brandlumeo"));
    return [...matches].sort((a, b) => {
      const aLlp = a.name.toLowerCase().includes("marketing llp") ? 1 : 0;
      const bLlp = b.name.toLowerCase().includes("marketing llp") ? 1 : 0;
      if (aLlp !== bLlp) return bLlp - aLlp;
      const aScore = (a.users || 0) * 10 + (a.usage?.invoices || 0) + (a.usage?.customers || 0);
      const bScore = (b.users || 0) * 10 + (b.usage?.invoices || 0) + (b.usage?.customers || 0);
      return bScore - aScore;
    });
  }, [tenants]);

  const brandlumeoTenant = brandlumeoMatches[0] || null;

  const [selectedTenantId, setSelectedTenantId] = useState<string>("");
  useEffect(() => {
    if (!selectedTenantId) {
      if (brandlumeoTenant) {
        setSelectedTenantId(brandlumeoTenant.id);
      } else if (tenants.length > 0) {
        setSelectedTenantId(tenants[0].id);
      }
    }
  }, [brandlumeoTenant, tenants, selectedTenantId]);

  const targetTenant = useMemo(
    () => tenants.find((t: TenantRow) => t.id === selectedTenantId) || null,
    [tenants, selectedTenantId]
  );

  const [files, setFiles] = useState<File[]>([]);
  const [includeSalaries, setIncludeSalaries] = useState(true);
  const [skipSuspected, setSkipSuspected] = useState(true);
  const [preview, setPreview] = useState<DataImportPreviewResult | null>(null);
  const [committed, setCommitted] = useState<DataImportCommitResult | null>(null);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  const buildForm = (mode: "preview" | "commit") => {
    const fd = new FormData();
    fd.append("mode", mode);
    fd.append("include_salaries", String(includeSalaries));
    fd.append("skip_suspected_duplicates", String(skipSuspected));
    for (const f of files) {
      fd.append("files", f);
    }
    return fd;
  };

  const previewMut = useMutation({
    mutationFn: async () => {
      if (!targetTenant) throw new Error("No target company selected.");
      return (await saasApi.dataImport(targetTenant.id, buildForm("preview"))) as DataImportPreviewResult;
    },
    onSuccess: (res) => {
      setErrorBanner(null);
      setCommitted(null);
      setPreview(res);
      toast.success(`Analyzed ${res.files_read.length} workbook(s) cleanly`);
    },
    onError: (e: any) => {
      const msg = e?.response?.data?.detail || (e?.response?.status ? `HTTP ${e.response.status}: ${e.message}` : e?.message) || "Preview failed";
      setErrorBanner(msg);
      toast.error(msg);
    },
  });

  const commitMut = useMutation({
    mutationFn: async () => {
      if (!targetTenant) throw new Error("No target company selected.");
      setErrorBanner(null);
      return (await saasApi.dataImport(targetTenant.id, buildForm("commit"))) as DataImportCommitResult;
    },
    onSuccess: (res) => {
      setErrorBanner(null);
      setCommitted(res);
      setPreview(null);
      toast.success(
        `Imported ${res.imported.customers} customers, ${res.imported.vendors} vendors, ${res.imported.products} products, ${res.imported.invoices} invoices, ${res.imported.quotes} quotes, ${res.imported.bills} bills, ${res.imported.expenses} expenses into ${res.company.name}`
      );
    },
    onError: (e: any) => {
      const msg = e?.response?.data?.detail || (e?.response?.status ? `HTTP ${e.response.status}: ${e.message}` : e?.message) || "Import failed";
      setErrorBanner(msg);
      toast.error(msg);
    },
  });

  const handleFilePick = (picked: FileList | null) => {
    if (!picked) return;
    const valid = Array.from(picked).filter((f) => /\.xlsx?$/i.test(f.name));
    if (valid.length === 0) {
      toast.error("Please select Excel (.xlsx) export files.");
      return;
    }
    setFiles((prev) => {
      const seen = new Set(prev.map((x) => `${x.name}:${x.size}`));
      const next = [...prev];
      for (const v of valid) {
        if (!seen.has(`${v.name}:${v.size}`)) next.push(v);
      }
      return next;
    });
    setPreview(null);
    setCommitted(null);
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Platform Migration"
        title="Financial Data Import"
        description="Safely migrate accounting Excel exports (Party Report, Sale Report, Purchase Report, Stock Detail, Expense Report, Custom Report, Item Details) into any selected CRM workspace with automatic duplicate detection."
      />

      {/* Target Company Selector */}
      <Panel title="Target Company Account" subtitle="Scoped strictly to the selected workspace — all other CRM companies remain untouched.">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          {loadingTenants ? (
            <div className="text-[13px] text-white/50">Loading workspaces…</div>
          ) : (
            <div className="flex flex-wrap items-center gap-3">
              <Select
                value={selectedTenantId}
                onChange={(val) => {
                  setSelectedTenantId(val);
                  setPreview(null);
                  setCommitted(null);
                }}
                className="w-full sm:w-96"
              >
                <option value="">Select company workspace…</option>
                {tenants.map((t: TenantRow) => (
                  <option key={t.id} value={t.id}>
                    {t.name} ({t.users} users · {t.usage.customers} customers · {t.usage.invoices} invoices)
                  </option>
                ))}
              </Select>
              {targetTenant && (
                <span className="inline-flex items-center gap-2 rounded-xl border border-emerald-400/25 bg-emerald-400/10 px-3 py-1.5 text-[12px] font-medium text-emerald-200">
                  <Building2 className="h-3.5 w-3.5" />
                  Importing into {targetTenant.name}
                </span>
              )}
            </div>
          )}

          {targetTenant && (
            <div className="text-[12px] text-white/45 tabular-nums">
              Existing CRM records: <strong className="text-white/80">{targetTenant.users}</strong> users ·{" "}
              <strong className="text-white/80">{targetTenant.usage.customers}</strong> customers ·{" "}
              <strong className="text-white/80">{targetTenant.usage.invoices}</strong> invoices ·{" "}
              <strong className="text-white/80">{targetTenant.usage.quotes}</strong> quotes
            </div>
          )}
        </div>
      </Panel>

      {/* Upload & Options */}
      <Panel
        title="1. Upload Excel Exports (.xlsx)"
        subtitle="You can upload one or multiple exports together (e.g. Sale Report + Custom Report) and add newer batches over coming days."
      >
        <div className="space-y-4">
          <label className="flex cursor-pointer flex-col items-center justify-center rounded-2xl border border-dashed border-white/15 bg-white/[0.02] px-6 py-10 text-center transition hover:border-[#D9B97A]/50 hover:bg-white/[0.04]">
            <Upload className="mb-3 h-7 w-7 text-[#E9D3A3]" />
            <div className="text-[14px] font-medium text-white">Click to select Excel (.xlsx) files</div>
            <div className="mt-1 text-[12px] text-white/40">
              Supports Party Report, Stock Detail Report, Sale Report, Purchase Report, Expense Report, Custom Report, and Item Details — duplicate rows across files or already in CRM are skipped automatically.
            </div>
            <input
              type="file"
              accept=".xlsx,.xls"
              multiple
              className="sr-only"
              onChange={(e) => handleFilePick(e.target.files)}
            />
          </label>

          {files.length > 0 && (
            <div className="space-y-2">
              {files.map((f, idx) => (
                <div
                  key={`${f.name}-${idx}`}
                  className="flex items-center justify-between rounded-xl border border-white/[0.08] bg-white/[0.03] px-4 py-2.5 text-[13px]"
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <FileSpreadsheet className="h-4 w-4 shrink-0 text-emerald-300" />
                    <span className="truncate font-medium text-white">{f.name}</span>
                    <span className="text-[11.5px] text-white/40">{(f.size / 1024).toFixed(1)} KB</span>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setFiles(files.filter((_, i) => i !== idx));
                      setPreview(null);
                    }}
                    className="rounded-lg p-1.5 text-white/40 hover:bg-white/5 hover:text-rose-300"
                    title="Remove file"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              ))}
            </div>
          )}

          <div className="flex flex-col gap-3 rounded-xl border border-white/[0.06] bg-white/[0.02] p-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="space-y-2 text-[12.5px]">
              <label className="flex items-center gap-2.5 text-white/80 cursor-pointer">
                <input
                  type="checkbox"
                  checked={skipSuspected}
                  onChange={(e) => { setSkipSuspected(e.target.checked); setPreview(null); }}
                  className="h-4 w-4 rounded accent-[#D9B97A]"
                />
                <span>Skip exact & suspected duplicates already in {targetTenant?.name || "selected CRM"} (Recommended)</span>
              </label>
              <label className="flex items-center gap-2.5 text-white/80 cursor-pointer">
                <input
                  type="checkbox"
                  checked={includeSalaries}
                  onChange={(e) => { setIncludeSalaries(e.target.checked); setPreview(null); }}
                  className="h-4 w-4 rounded accent-[#D9B97A]"
                />
                <span>Include salary expense rows (`SALARY FOR ...`) into Financial Expenses</span>
              </label>
            </div>

            <Button
              variant="gold"
              disabled={!targetTenant || files.length === 0}
              loading={previewMut.isPending}
              onClick={() => previewMut.mutate()}
            >
              <ShieldCheck className="h-4 w-4" />
              Analyze & Preview (Dry Run)
            </Button>
          </div>
        </div>
      </Panel>

      {/* Persistent Error Banner */}
      {errorBanner && (
        <div className="flex items-start justify-between gap-3 rounded-2xl border border-rose-500/35 bg-rose-500/10 p-4 text-[13px] text-rose-200">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
            <div>
              <div className="font-semibold text-rose-100">Import Error</div>
              <div className="mt-0.5 text-rose-200/90 break-words">{errorBanner}</div>
            </div>
          </div>
          <button type="button" onClick={() => setErrorBanner(null)} className="text-xs text-rose-300/70 hover:text-rose-100">
            Dismiss
          </button>
        </div>
      )}

      {/* Success Banner after Commit */}
      {committed && (
        <Panel>
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-3">
              <CheckCircle2 className="mt-0.5 h-6 w-6 shrink-0 text-emerald-400" />
              <div>
                <h3 className="text-[15px] font-semibold text-white">Import Completed into {committed.company.name}</h3>
                <p className="mt-1 text-[13px] text-white/65">
                  Created <strong>{committed.imported.customers}</strong> customers,{" "}
                  <strong>{committed.imported.vendors}</strong> vendors,{" "}
                  <strong>{committed.imported.products}</strong> products,{" "}
                  <strong>{committed.imported.invoices}</strong> invoices,{" "}
                  <strong>{committed.imported.quotes}</strong> estimates/quotes,{" "}
                  <strong>{committed.imported.bills}</strong> purchase bills,{" "}
                  <strong>{committed.imported.purchase_orders}</strong> purchase orders, and{" "}
                  <strong>{committed.imported.expenses}</strong> expenses.{" "}
                  Skipped <strong>{committed.imported.duplicates_skipped}</strong> duplicate records.
                </p>
              </div>
            </div>
            <Button variant="secondary" onClick={() => { setFiles([]); setCommitted(null); }}>
              Upload Next Batch
            </Button>
          </div>
        </Panel>
      )}

      {/* Preview Dashboard */}
      {preview && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <Kpi label="New Customers" value={preview.summary.customers_new} hint={`${preview.summary.customers_matched} already in CRM`} />
            <Kpi label="New Vendors" value={preview.summary.vendors_new} hint={`${preview.summary.vendors_matched} already in CRM`} />
            <Kpi label="New Products" value={preview.summary.products_new} hint={`${preview.summary.products_matched} already in CRM`} />
            <Kpi label="Duplicates Skipped" value={preview.summary.duplicates_skipped} tone="gold" hint="Not added again" />
            <Kpi label="Invoices Ready" value={preview.summary.invoices_to_import} hint={`Total ${inr(Number(preview.summary.total_sales_amount))}`} />
            <Kpi label="Quotes / Est." value={preview.summary.quotes_to_import} hint="Estimates mapped" />
            <Kpi label="Purchase Bills" value={preview.summary.bills_to_import} hint={`Total ${inr(Number(preview.summary.total_bills_amount))}${preview.summary.purchase_orders_to_import ? ` · +${preview.summary.purchase_orders_to_import} POs` : ""}`} />
            <Kpi label="Expenses Ready" value={preview.summary.expenses_to_import} hint={`Total ${inr(Number(preview.summary.total_expense_amount))}`} />
          </div>

          {/* Anomalies / Info Callouts */}
          {preview.anomalies.length > 0 && (
            <Panel title="Data Checks & Accounting Safeguards">
              <div className="space-y-2">
                {preview.anomalies.map((a, idx) => (
                  <div key={idx} className="flex items-start gap-2.5 rounded-xl border border-amber-400/20 bg-amber-400/[0.06] p-3 text-[12.5px]">
                    <Info className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" />
                    <div>
                      <span className="font-semibold text-amber-200">{a.kind}</span>{" "}
                      <span className="font-mono text-white/60">({a.ref})</span>:{" "}
                      <span className="text-white/80">{a.detail}</span>
                    </div>
                  </div>
                ))}
              </div>
            </Panel>
          )}

          {/* Spender & Payment Account Mapping */}
          {preview.spender_mapping.length > 0 && (
            <Panel title="Spender & Account Attribution (Payment Type -> CRM)" padded={false}>
              <Table>
                <thead>
                  <tr>
                    <Th>Source Payment Type</Th>
                    <Th>Matched CRM Spender</Th>
                    <Th>CRM Expense Type</Th>
                    <Th>Rows</Th>
                    <Th className="text-right">Total</Th>
                  </tr>
                </thead>
                <tbody>
                  {preview.spender_mapping.map((s) => (
                    <tr key={s.vyapar_payment_type}>
                      <Td className="font-medium text-white">{s.vyapar_payment_type}</Td>
                      <Td>
                        {s.matched_crm_user ? (
                          <span className="inline-flex items-center gap-1.5 text-emerald-300">
                            <Users className="h-3.5 w-3.5" />
                            {s.matched_crm_user}
                          </span>
                        ) : (
                          <span className="text-white/45">Company Account / Petty Cash</span>
                        )}
                      </Td>
                      <Td>
                        <Badge className="border-white/10 bg-white/[0.04] text-white/70">
                          {s.expense_type.replace("_", " ")}
                        </Badge>
                      </Td>
                      <Td className="tabular-nums">{s.count}</Td>
                      <Td className="text-right tabular-nums font-medium text-white">{inr(Number(s.total))}</Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </Panel>
          )}

          {/* Duplicates Skipped Preview */}
          {preview.duplicates.length > 0 && (
            <Panel
              title={`Duplicates Identified & Will Be Skipped (${preview.duplicates.length})`}
              subtitle={`Exact and suspected duplicates already inside ${preview.company.name} or repeated inside your Excel files.`}
              padded={false}
            >
              <Table>
                <thead>
                  <tr>
                    <Th>Type</Th>
                    <Th>Reference #</Th>
                    <Th>Party / Account</Th>
                    <Th>Amount</Th>
                    <Th>Why Skipped</Th>
                  </tr>
                </thead>
                <tbody>
                  {preview.duplicates.map((d, i) => (
                    <tr key={i}>
                      <Td><Badge className="border-amber-400/20 bg-amber-400/10 text-amber-200">{d.kind}</Badge></Td>
                      <Td className="font-mono text-white/85">{d.ref}</Td>
                      <Td>{d.party || "—"}</Td>
                      <Td className="tabular-nums">{inr(Number(d.amount || 0))}</Td>
                      <Td className="text-white/60 whitespace-normal">{d.reason}</Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </Panel>
          )}

          {/* Sample Records to Import */}
          {preview.sample_invoices.length > 0 && (
            <Panel title={`Preview: Invoices to Import (${preview.summary.invoices_to_import} total, showing first ${preview.sample_invoices.length})`} padded={false}>
              <Table>
                <thead>
                  <tr>
                    <Th>Invoice #</Th>
                    <Th>Date</Th>
                    <Th>Customer</Th>
                    <Th>Items</Th>
                    <Th className="text-right">Total</Th>
                    <Th className="text-right">Received</Th>
                    <Th className="text-right">Balance</Th>
                  </tr>
                </thead>
                <tbody>
                  {preview.sample_invoices.map((i) => (
                    <tr key={i.invoice_number}>
                      <Td className="font-mono text-white">{i.invoice_number}</Td>
                      <Td className="tabular-nums">{i.date}</Td>
                      <Td className="text-white/90">{i.party}</Td>
                      <Td className="tabular-nums">{i.items_count}</Td>
                      <Td className="text-right tabular-nums text-white">{inr(Number(i.total))}</Td>
                      <Td className="text-right tabular-nums text-emerald-300">{inr(Number(i.received))}</Td>
                      <Td className="text-right tabular-nums text-amber-300">{inr(Number(i.balance))}</Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </Panel>
          )}

          {preview.sample_bills?.length > 0 && (
            <Panel title={`Preview: Purchase Bills to Import (${preview.summary.bills_to_import} total, showing first ${preview.sample_bills.length})`} padded={false}>
              <Table>
                <thead>
                  <tr>
                    <Th>Ref / Bill #</Th>
                    <Th>Type</Th>
                    <Th>Date</Th>
                    <Th>Vendor</Th>
                    <Th>Items</Th>
                    <Th className="text-right">Total</Th>
                    <Th className="text-right">Paid</Th>
                    <Th className="text-right">Balance</Th>
                  </tr>
                </thead>
                <tbody>
                  {preview.sample_bills.map((b, idx) => (
                    <tr key={`${b.vendor_reference}-${idx}`}>
                      <Td className="font-mono text-white">{b.vendor_reference}</Td>
                      <Td><Badge className="border-white/10 bg-white/[0.04] text-white/75">{b.kind}</Badge></Td>
                      <Td className="tabular-nums">{b.date}</Td>
                      <Td className="text-white/90">{b.vendor}</Td>
                      <Td className="tabular-nums">{b.items_count}</Td>
                      <Td className="text-right tabular-nums text-white">{inr(Number(b.total))}</Td>
                      <Td className="text-right tabular-nums text-emerald-300">{inr(Number(b.paid))}</Td>
                      <Td className="text-right tabular-nums text-amber-300">{inr(Number(b.balance))}</Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </Panel>
          )}

          {preview.sample_products?.length > 0 && (
            <Panel title={`Preview: Products / Stock Catalog to Import (${preview.summary.products_new} total, showing first ${preview.sample_products.length})`} padded={false}>
              <Table>
                <thead>
                  <tr>
                    <Th>Product Name</Th>
                    <Th>SKU / Code</Th>
                    <Th>HSN/SAC</Th>
                    <Th>Unit</Th>
                    <Th className="text-right">Sale Price</Th>
                    <Th className="text-right">Tax %</Th>
                  </tr>
                </thead>
                <tbody>
                  {preview.sample_products.map((p, idx) => (
                    <tr key={`${p.name}-${idx}`}>
                      <Td className="text-white/90">{p.name}</Td>
                      <Td className="font-mono text-white/70">{p.sku || "—"}</Td>
                      <Td className="font-mono text-white/70">{p.hsn_sac_code || "—"}</Td>
                      <Td>{p.unit || "—"}</Td>
                      <Td className="text-right tabular-nums text-white">{inr(Number(p.price))}</Td>
                      <Td className="text-right tabular-nums text-white/80">{p.tax_rate}%</Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </Panel>
          )}

          {/* Confirm Import Footer */}
          <Panel>
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-start gap-2.5 text-[13px] text-white/70">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#D9B97A]" />
                <span>
                  Ready to import <strong className="text-white">{preview.summary.customers_new}</strong> customers,{" "}
                  <strong className="text-white">{preview.summary.vendors_new}</strong> vendors,{" "}
                  <strong className="text-white">{preview.summary.products_new}</strong> products,{" "}
                  <strong className="text-white">{preview.summary.invoices_to_import}</strong> invoices,{" "}
                  <strong className="text-white">{preview.summary.quotes_to_import}</strong> quotes,{" "}
                  <strong className="text-white">{preview.summary.bills_to_import}</strong> bills, and{" "}
                  <strong className="text-white">{preview.summary.expenses_to_import}</strong> expenses into{" "}
                  <strong className="text-[#E9D3A3]">{preview.company.name}</strong> (Sales Received{" "}
                  {inr(Number(preview.summary.total_received_amount))} / Pending{" "}
                  {inr(Number(preview.summary.total_pending_amount))}).
                </span>
              </div>
              <Button variant="gold" loading={commitMut.isPending} onClick={() => commitMut.mutate()}>
                <CheckCircle2 className="h-4 w-4" />
                Confirm & Import to {preview.company.name}
              </Button>
            </div>
          </Panel>
        </div>
      )}
    </div>
  );
}

