"use client";

import { use, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import dynamic from "next/dynamic";
import type ReactSignatureCanvas from "react-signature-canvas";
import { toast } from "sonner";
import { CheckCircle2, Download, Loader2, Truck } from "lucide-react";
import { usePublicDeliveryNote, useSignPublicDeliveryNote } from "@/lib/queries";
import type { DeliveryNoteItem } from "@/lib/types";

const SignatureCanvas = dynamic(() => import("react-signature-canvas"), { ssr: false });

export default function PublicDeliveryNotePage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = use(params);
  const searchParams = useSearchParams();
  const shouldPrint = searchParams.get("print") === "true";

  const { data: note, isLoading, error } = usePublicDeliveryNote(token);
  const signMutation = useSignPublicDeliveryNote();
  const [logoFailed, setLogoFailed] = useState(false);
  const [receivedByName, setReceivedByName] = useState("");
  const sigCanvas = useRef<ReactSignatureCanvas>(null);

  useEffect(() => {
    setLogoFailed(false);
  }, [note?.settings?.invoice_logo]);

  const fontFamily = note?.settings?.template_font_family || "Inter";

  const FONT_GOOGLE_URL: Record<string, string> = {
    Inter: "https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap",
    Roboto: "https://fonts.googleapis.com/css2?family=Roboto:wght@400;500;700&display=swap",
    Outfit: "https://fonts.googleapis.com/css2?family=Outfit:wght@400;500;600;700&display=swap",
    serif: "https://fonts.googleapis.com/css2?family=Noto+Serif:wght@400;500;600;700&display=swap",
  };

  const FONT_STACK: Record<string, string> = {
    Inter: '"Inter", ui-sans-serif, system-ui, sans-serif',
    Roboto: '"Roboto", ui-sans-serif, system-ui, sans-serif',
    Outfit: '"Outfit", ui-sans-serif, system-ui, sans-serif',
    serif: '"Noto Serif", "Times New Roman", Cambria, Times, serif',
  };

  const resolvedFontStack = FONT_STACK[fontFamily] ?? FONT_STACK["Inter"];

  useEffect(() => {
    const url = FONT_GOOGLE_URL[fontFamily];
    if (!url) return;
    const id = `gfont-${fontFamily}`;
    if (document.getElementById(id)) return;
    const link = document.createElement("link");
    link.id = id;
    link.rel = "stylesheet";
    link.href = url;
    document.head.appendChild(link);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fontFamily]);

  useEffect(() => {
    if (note) {
      document.title = `DeliveryNote_${note.delivery_note_number}`;
    }
    if (!shouldPrint || !note || isLoading) return;

    let cancelled = false;
    const waitAndPrint = async () => {
      await new Promise((r) => setTimeout(r, 350));
      if (cancelled) return;
      try {
        const activeWebFont = fontFamily === "serif" ? '"Noto Serif"' : `"${fontFamily}"`;
        if ((document as any).fonts?.load) {
          await Promise.race([
            Promise.allSettled([
              (document as any).fonts.load(`400 16px ${activeWebFont}`),
              (document as any).fonts.load(`600 16px ${activeWebFont}`),
              (document as any).fonts.load(`700 16px ${activeWebFont}`),
            ]),
            new Promise((r) => setTimeout(r, 2000)),
          ]);
        }
        if ((document as any).fonts?.ready) {
          await Promise.race([(document as any).fonts.ready, new Promise((r) => setTimeout(r, 2000))]);
        }
        const imgs = Array.from(document.images || []);
        await Promise.race([
          Promise.all(
            imgs.map((img) =>
              img.complete
                ? Promise.resolve()
                : new Promise<void>((resolve) => {
                    img.addEventListener("load", () => resolve(), { once: true });
                    img.addEventListener("error", () => resolve(), { once: true });
                  })
            )
          ),
          new Promise((r) => setTimeout(r, 4000)),
        ]);
      } catch {
        // continue to print
      }
      if (!cancelled) {
        window.print();
      }
    };
    waitAndPrint();
    return () => {
      cancelled = true;
    };
  }, [shouldPrint, note, isLoading, fontFamily]);

  if (isLoading) {
    return (
      <div className="min-h-screen bg-bone flex items-center justify-center">
        <Loader2 className="w-8 h-8 animate-spin text-ink" />
      </div>
    );
  }

  if (error || !note) {
    return (
      <div className="min-h-screen bg-bone flex items-center justify-center p-4 text-center">
        <div>
          <h1 className="text-2xl font-bold text-ink mb-2">Delivery Note Not Found</h1>
          <p className="text-muted">This delivery note may have been deleted or the link is invalid.</p>
        </div>
      </div>
    );
  }

  const accentColor = note.settings?.template_accent_color || "#4F46E5";
  const isSigned = Boolean(note.receiver_signature);
  const scale = note.settings?.template_scale || "Standard";
  const fontSizePx = ({ Small: "13px", Standard: "15px", Large: "17px" } as Record<string, string>)[scale] ?? "15px";

  const recipientName = note.customer_name || note.customer_details?.name || "Recipient";
  const recipientEmail = note.customer_email || note.customer_details?.email || "";
  const recipientPhone = note.customer_phone || note.customer_details?.phone || "";
  const recipientAddress = note.delivery_address || note.customer_details?.custom_data?.address || "";

  const handleConfirmDelivery = () => {
    if (!sigCanvas.current || sigCanvas.current.isEmpty()) {
      toast.error("Please provide the receiver's signature.");
      return;
    }
    if (!receivedByName.trim()) {
      toast.error("Please enter the receiver's name.");
      return;
    }
    const receiver_signature = sigCanvas.current.getTrimmedCanvas().toDataURL("image/png");
    signMutation.mutate(
      { token, payload: { receiver_signature, received_by_name: receivedByName.trim() } },
      {
        onSuccess: () => toast.success("Delivery signed and marked as Delivered"),
        onError: (err: any) => toast.error(err?.response?.data?.error || "Could not submit signature."),
      }
    );
  };

  return (
    <>
      <style dangerouslySetInnerHTML={{ __html: `
        :root {
          font-size: ${fontSizePx} !important;
        }
        .dn-container, .dn-container * {
          font-family: ${resolvedFontStack} !important;
          font-variant-numeric: lining-nums tabular-nums !important;
          font-feature-settings: "lnum" 1, "tnum" 1 !important;
        }
        .force-light-mode {
          --color-bone: 244 239 230 !important;
          --color-bone-2: 236 230 216 !important;
          --color-paper: 250 246 238 !important;
          --color-ink: 26 23 20 !important;
          --color-ink-2: 61 54 45 !important;
          --color-muted: 122 111 95 !important;
          --color-line: 221 212 192 !important;
          --color-line-2: 232 224 206 !important;
          color: rgb(var(--color-ink)) !important;
        }
        @media print {
          @page {
            size: A4;
            margin: 0;
          }
          body, html {
            background-color: white !important;
            -webkit-print-color-adjust: exact;
            print-color-adjust: exact;
          }
          .dn-container {
            padding: 8mm 10mm !important;
          }
        }
      ` }} />

      <div className="dn-container min-h-screen print:!min-h-0 print:!bg-white bg-bone py-10 print:py-0 px-4 sm:px-6 lg:px-8 print:px-0">
        <div className="w-full max-w-4xl mx-auto space-y-6 print:space-y-0 print:max-w-none print:w-full">
          {/* Screen Action Bar */}
          <div className="flex flex-wrap items-center justify-between gap-3 print:hidden">
            <div className="flex items-center gap-2 text-sm text-muted">
              <Truck className="w-4 h-4 text-ink" />
              <span>Delivery Note <strong className="text-ink">{note.delivery_note_number}</strong></span>
            </div>
            <button
              onClick={() => window.print()}
              className="inline-flex items-center gap-2 bg-ink text-paper px-4 py-2 rounded-lg text-sm font-medium hover:opacity-90 transition-opacity shadow-sm"
            >
              <Download className="w-4 h-4" />
              Print / Download PDF
            </button>
          </div>

          {/* Printable Delivery Note */}
          <div className="force-light-mode rounded-3xl shadow-[0_20px_60px_-15px_rgba(0,0,0,0.1)] border border-line p-8 md:p-12 print:shadow-none print:border-none print:p-0 bg-white">
            {/* Header */}
            <div className="flex flex-col sm:flex-row print:flex-row justify-between items-start gap-6 border-b border-line/60 pb-6 mb-6 print:pb-3 print:mb-4">
              <div className="flex flex-col items-start">
                {note.settings?.invoice_logo && !logoFailed ? (
                  <img
                    src={note.settings.invoice_logo}
                    alt="Company Logo"
                    loading="eager"
                    decoding="sync"
                    onError={() => setLogoFailed(true)}
                    className="max-h-20 print:max-h-14 max-w-[230px] w-auto object-contain object-left mb-3 print:mb-1.5"
                  />
                ) : (
                  <div className="text-2xl font-bold tracking-tight text-ink mb-2">{note.company?.name || "Company"}</div>
                )}
                <h1 className="text-2xl md:text-3xl print:text-2xl font-bold tracking-tight text-ink uppercase">
                  Delivery Note
                </h1>
                <p className="text-sm font-semibold uppercase tracking-wider text-muted mt-0.5">
                  {note.delivery_note_number}
                </p>
              </div>

              <div className="text-left sm:text-right print:text-right">
                <h2 className="text-lg md:text-xl font-semibold text-ink">{note.company?.name || "Company"}</h2>
                {note.company?.company_website && (
                  <p className="text-sm text-muted mt-0.5">{note.company.company_website.replace(/^https?:\/\//, "")}</p>
                )}
                {note.company?.company_email && (
                  <p className="text-sm text-muted">{note.company.company_email}</p>
                )}
                <div className="mt-3 space-y-0.5 text-sm">
                  <p className="text-muted">Delivery Date: <span className="font-medium text-ink">{note.delivery_date}</span></p>
                  {note.reference_number && (
                    <p className="text-muted">Reference #: <span className="font-medium text-ink">{note.reference_number}</span></p>
                  )}
                  <p className="text-muted">
                    Status: <span className="font-semibold capitalize text-ink">{note.status.replace("_", " ")}</span>
                  </p>
                </div>
                <div className="h-0.5 w-12 sm:ml-auto print:ml-auto mt-4 print:mt-2 rounded-full" style={{ backgroundColor: accentColor }} />
              </div>
            </div>

            {/* Recipient & Dispatch Grid */}
            <div className="grid grid-cols-1 sm:grid-cols-2 print:grid-cols-2 gap-6 mb-8 print:mb-4">
              <div>
                <h3 className="text-xs font-bold uppercase tracking-widest mb-2" style={{ color: accentColor }}>
                  Deliver To
                </h3>
                <div className="font-bold text-lg text-ink">{recipientName}</div>
                {recipientPhone && <div className="text-sm text-muted mt-0.5">{recipientPhone}</div>}
                {recipientEmail && <div className="text-sm text-muted">{recipientEmail}</div>}
                {recipientAddress && (
                  <div className="text-sm text-muted mt-1.5 whitespace-pre-wrap leading-relaxed">{recipientAddress}</div>
                )}
              </div>

              <div className="sm:text-right print:text-right">
                <h3 className="text-xs font-bold uppercase tracking-widest text-muted mb-2">Dispatch Details</h3>
                <div className="space-y-1 text-sm">
                  {note.source_info && (
                    <p className="text-muted">
                      Source ({note.source_info.type.toUpperCase()}): <span className="font-medium text-ink">{note.source_info.number}</span>
                    </p>
                  )}
                  {note.driver_name && (
                    <p className="text-muted">Driver / Carrier: <span className="font-medium text-ink">{note.driver_name}</span></p>
                  )}
                  {note.vehicle_number && (
                    <p className="text-muted">Vehicle / Tracking: <span className="font-medium text-ink">{note.vehicle_number}</span></p>
                  )}
                  {note.delivered_by_name && (
                    <p className="text-muted">Dispatched By: <span className="font-medium text-ink">{note.delivered_by_name}</span></p>
                  )}
                </div>
              </div>
            </div>

            {/* Items Table */}
            <div className="overflow-x-auto print:overflow-visible mb-8 print:mb-4">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b-2 border-line bg-bone/40">
                    <th className="py-3 print:py-2 px-3 text-[11px] font-bold uppercase tracking-widest text-muted w-10">#</th>
                    <th className="py-3 print:py-2 px-3 text-[11px] font-bold uppercase tracking-widest text-muted">Item & Description</th>
                    <th className="py-3 print:py-2 px-3 text-[11px] font-bold uppercase tracking-widest text-muted text-right whitespace-nowrap">Qty</th>
                    <th className="py-3 print:py-2 px-3 text-[11px] font-bold uppercase tracking-widest text-muted text-right whitespace-nowrap">Unit</th>
                    <th className="py-3 print:py-2 px-3 text-[11px] font-bold uppercase tracking-widest text-muted">Remarks</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {note.items.map((item: DeliveryNoteItem, idx: number) => (
                    <tr key={idx} className={idx % 2 === 0 ? "bg-white" : "bg-bone/20"}>
                      <td className="py-3.5 print:py-2 px-3 text-sm text-muted">{idx + 1}</td>
                      <td className="py-3.5 print:py-2 px-3">
                        <div className="font-semibold text-ink text-sm">{item.name}</div>
                        {item.description && <div className="text-xs text-muted mt-0.5 leading-relaxed">{item.description}</div>}
                      </td>
                      <td className="py-3.5 print:py-2 px-3 text-right font-semibold text-ink text-sm whitespace-nowrap">
                        {item.quantity}
                      </td>
                      <td className="py-3.5 print:py-2 px-3 text-right text-sm text-muted whitespace-nowrap">
                        {item.unit || "—"}
                      </td>
                      <td className="py-3.5 print:py-2 px-3 text-xs text-muted">
                        {item.remarks || "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Notes & Terms */}
            {(note.notes || note.terms) && (
              <div className="grid grid-cols-1 sm:grid-cols-2 print:grid-cols-2 gap-6 border-t border-line/60 pt-5 mb-8 print:pt-3 print:mb-4 text-xs text-muted">
                {note.notes && (
                  <div>
                    <div className="font-bold uppercase tracking-widest text-[11px] text-ink mb-1">Delivery Notes</div>
                    <p className="whitespace-pre-wrap leading-relaxed">{note.notes}</p>
                  </div>
                )}
                {note.terms && (
                  <div>
                    <div className="font-bold uppercase tracking-widest text-[11px] text-ink mb-1">Terms</div>
                    <p className="whitespace-pre-wrap leading-relaxed">{note.terms}</p>
                  </div>
                )}
              </div>
            )}

            {/* Signature / Received-By Section */}
            <div className="border-t border-line/60 pt-6 print:pt-4 grid grid-cols-1 sm:grid-cols-2 print:grid-cols-2 gap-8 print:break-inside-avoid">
              {/* Delivered By */}
              <div className="space-y-3">
                <div className="text-[11px] font-bold uppercase tracking-widest text-muted">
                  Dispatched / Delivered By
                </div>
                {note.settings?.authorised_signatory_signature && note.settings?.show_authorised_signatory ? (
                  <img
                    src={note.settings.authorised_signatory_signature}
                    alt="Authorised Signatory"
                    className="h-14 object-contain"
                  />
                ) : (
                  <div className="h-16 border-b border-line" />
                )}
                <div className="text-xs text-muted space-y-0.5">
                  <div>Name: <span className="font-medium text-ink">{note.delivered_by_name || note.driver_name || "______________________"}</span></div>
                  <div>Date: <span className="font-medium text-ink">{note.delivery_date}</span></div>
                </div>
              </div>

              {/* Received By */}
              <div className="space-y-3">
                <div className="text-[11px] font-bold uppercase tracking-widest text-muted">
                  Received By (Customer Signature)
                </div>
                {isSigned ? (
                  <div className="space-y-2">
                    <img
                      src={note.receiver_signature}
                      alt="Receiver Signature"
                      className="h-16 object-contain border border-line/50 rounded p-1 bg-white"
                    />
                    <div className="text-xs text-emerald-700 font-medium inline-flex items-center gap-1">
                      <CheckCircle2 className="w-3.5 h-3.5" /> Confirmed received in good condition
                    </div>
                  </div>
                ) : (
                  <div className="h-16 border-b border-line flex items-end pb-1 text-[10px] text-muted">
                    Signature & Company Stamp
                  </div>
                )}
                <div className="text-xs text-muted space-y-0.5">
                  <div>Receiver Name: <span className="font-medium text-ink">{note.received_by_name || "______________________"}</span></div>
                  <div>
                    Date & Time:{" "}
                    <span className="font-medium text-ink">
                      {note.received_at ? new Date(note.received_at).toLocaleString() : "______________________"}
                    </span>
                  </div>
                </div>
              </div>
            </div>

            {note.settings?.footer_text && (
              <div className="mt-8 pt-4 border-t border-line/40 text-center text-xs text-muted">
                {note.settings.footer_text}
              </div>
            )}
          </div>

          {/* Optional Online Receiver Confirmation (Hidden on Print) */}
          {!isSigned && note.status !== "cancelled" && (
            <div className="bg-paper border border-line rounded-2xl p-6 shadow-sm print:hidden space-y-4">
              <div>
                <h3 className="font-serif text-lg text-ink">Sign & Confirm Delivery Receipt</h3>
                <p className="text-xs text-muted mt-0.5">
                  Optional digital acknowledgement — or print the Delivery Note above for a physical pen signature.
                </p>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 items-end">
                <div>
                  <label className="label">Receiver Full Name</label>
                  <input
                    type="text"
                    value={receivedByName}
                    onChange={(e) => setReceivedByName(e.target.value)}
                    placeholder="Enter receiver's full name"
                    className="input"
                  />
                </div>
                <div className="space-y-1.5">
                  <div className="flex justify-between items-center">
                    <span className="label mb-0">Receiver Signature</span>
                    <button
                      type="button"
                      onClick={() => sigCanvas.current?.clear()}
                      className="text-xs text-muted hover:text-ink underline"
                    >
                      Clear
                    </button>
                  </div>
                  <div className="border border-line rounded-lg bg-white overflow-hidden">
                    <SignatureCanvas
                      // @ts-expect-error dynamic component ref forwarding
                      ref={sigCanvas}
                      canvasProps={{ className: "w-full h-28" }}
                    />
                  </div>
                </div>
              </div>
              <div className="flex justify-end">
                <button
                  type="button"
                  disabled={signMutation.isPending}
                  onClick={handleConfirmDelivery}
                  className="inline-flex items-center gap-2 bg-emerald-600 hover:bg-emerald-700 text-white px-5 py-2.5 rounded-lg text-sm font-medium transition-colors"
                >
                  {signMutation.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle2 className="w-4 h-4" />}
                  Confirm Delivery
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </>
  );
}

