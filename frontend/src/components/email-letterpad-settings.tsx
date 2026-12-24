"use client";

import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  CheckCircle,
  FileText,
  Image as ImageIcon,
  LayoutTemplate,
  Loader2,
  Send,
  Trash2,
  UploadCloud,
} from "lucide-react";
import { useCurrentCompany, useCurrentUser, useInvoiceSettings } from "@/lib/queries";
import { sendTestLetterpad, updateCompany, uploadAttachment } from "@/lib/api";
import { EmailLetterpadFrame } from "@/components/email-letterpad-preview";

const PRESET_COLORS = ["#1A1714", "#FF5B1F", "#0F766E", "#1D4ED8", "#7C3AED", "#991B1B"];

export function EmailLetterpadSettings() {
  const queryClient = useQueryClient();
  const { data: company, isLoading } = useCurrentCompany();
  const { data: invoiceSettings } = useInvoiceSettings();
  const { data: currentUser } = useCurrentUser();

  const [enabled, setEnabled] = useState(false);
  const [mode, setMode] = useState<"structured" | "banner">("structured");
  const [logo, setLogo] = useState("");
  const [accentColor, setAccentColor] = useState("#1A1714");
  const [tagline, setTagline] = useState("");
  const [signature, setSignature] = useState("");
  const [footer, setFooter] = useState("");
  const [uploading, setUploading] = useState(false);
  const [testEmail, setTestEmail] = useState("");
  const [testing, setTesting] = useState(false);

  useEffect(() => {
    if (!company) return;
    setEnabled(Boolean(company.email_letterhead_enabled));
    setMode(company.email_letterhead_mode === "banner" ? "banner" : "structured");
    setLogo(company.email_letterhead_logo || "");
    setAccentColor(company.email_letterhead_accent_color || "#1A1714");
    setTagline(company.email_letterhead_tagline || "");
    setSignature(
      company.email_letterhead_signature ||
        `Warm regards,\n{{user_name}}\n${company.name || "{{company_name}}"}`,
    );
    setFooter(company.email_letterhead_footer || "");
  }, [company]);

  useEffect(() => {
    if (currentUser?.email && !testEmail) {
      setTestEmail(currentUser.email);
    }
  }, [currentUser?.email, testEmail]);

  const saveMut = useMutation({
    mutationFn: () =>
      updateCompany({
        email_letterhead_enabled: enabled,
        email_letterhead_mode: mode,
        email_letterhead_logo: logo,
        email_letterhead_accent_color: accentColor,
        email_letterhead_tagline: tagline,
        email_letterhead_signature: signature,
        email_letterhead_footer: footer,
      }),
    onSuccess: (updated) => {
      queryClient.setQueryData(["companies", "current"], updated);
      void queryClient.invalidateQueries({ queryKey: ["companies", "current"] });
      toast.success("Company email letterpad saved.");
    },
    onError: (err: any) => {
      toast.error(err?.response?.data?.detail || "Failed to save letterpad settings.");
    },
  });

  const handleUploadImage = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const formData = new FormData();
    formData.append("file", file);
    setUploading(true);
    try {
      const uploaded = await uploadAttachment(formData);
      setLogo(uploaded.file_url);
      toast.success("Image uploaded. Click Save Letterpad Settings to apply.");
    } catch {
      toast.error("Failed to upload image.");
    } finally {
      setUploading(false);
    }
  };

  const handleSendTest = async () => {
    setTesting(true);
    try {
      // Save current settings first so the inbox test matches the preview
      await saveMut.mutateAsync();
      const res = await sendTestLetterpad(testEmail.trim() || undefined);
      toast.success(res.detail || "Test email sent.");
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || "Failed to send test letterpad email.");
    } finally {
      setTesting(false);
    }
  };

  const senderName =
    currentUser?.first_name
      ? `${currentUser.first_name} ${currentUser.last_name || ""}`.trim()
      : currentUser?.username || "Team Member";

  const previewLogo =
    logo || (mode === "structured" ? invoiceSettings?.invoice_logo || company?.effective_letterhead_logo || "" : "");

  if (isLoading) {
    return (
      <div className="p-8 flex items-center justify-center text-muted text-sm gap-2">
        <Loader2 className="w-4 h-4 animate-spin" /> Loading letterpad settings...
      </div>
    );
  }

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-line pb-4">
        <div>
          <h3 className="text-xl sm:text-2xl font-serif text-ink">Company Email Letterpad</h3>
          <p className="text-sm text-muted mt-0.5">
            Automatically preload your branded header, signature, and company footer on outgoing CRM emails.
          </p>
        </div>
        <button
          type="button"
          onClick={() => saveMut.mutate()}
          disabled={saveMut.isPending}
          className="btn btn-primary inline-flex items-center justify-center gap-2 shrink-0"
        >
          {saveMut.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle className="w-4 h-4" />}
          Save Letterpad Settings
        </button>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        {/* Left Controls */}
        <div className="xl:col-span-6 space-y-5 bg-paper border border-line rounded-xl p-4 sm:p-6">
          {/* Master toggle */}
          <label className="flex items-start justify-between gap-4 p-3.5 rounded-lg border border-line bg-bone/50 cursor-pointer">
            <div>
              <div className="text-sm font-semibold text-ink">Preload Letterpad on Outgoing Emails</div>
              <div className="text-xs text-muted mt-0.5">
                Wraps CRM emails (direct customer/lead mails, templates, and campaigns) inside this company letterpad.
              </div>
            </div>
            <input
              type="checkbox"
              checked={enabled}
              onChange={(e) => setEnabled(e.target.checked)}
              className="mt-1 h-4 w-4 accent-[#1A1714] shrink-0"
            />
          </label>

          {/* Header Style Mode */}
          <div className="space-y-2">
            <label className="label">Letterpad Header Style</label>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <button
                type="button"
                onClick={() => setMode("structured")}
                className={`p-3 rounded-lg border text-left transition-all ${
                  mode === "structured"
                    ? "border-ink bg-bone ring-1 ring-ink/20"
                    : "border-line hover:bg-bone/40"
                }`}
              >
                <div className="flex items-center gap-2 text-sm font-semibold text-ink">
                  <LayoutTemplate className="w-4 h-4 text-accent" />
                  Structured Header
                </div>
                <p className="text-[11.5px] text-muted mt-1">
                  Logo + Company Name + tagline + contact bar &amp; brand accent.
                </p>
              </button>
              <button
                type="button"
                onClick={() => setMode("banner")}
                className={`p-3 rounded-lg border text-left transition-all ${
                  mode === "banner"
                    ? "border-ink bg-bone ring-1 ring-ink/20"
                    : "border-line hover:bg-bone/40"
                }`}
              >
                <div className="flex items-center gap-2 text-sm font-semibold text-ink">
                  <ImageIcon className="w-4 h-4 text-accent" />
                  Custom Banner Image
                </div>
                <p className="text-[11.5px] text-muted mt-1">
                  Upload a full-width Canva / designed letterpad header PNG or JPG.
                </p>
              </button>
            </div>
          </div>

          {/* Logo / Banner Upload */}
          <div className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label className="label mb-0">
                {mode === "banner" ? "Letterpad Banner Image (Recommended 1280×260 px)" : "Header Logo"}
              </label>
              <div className="flex items-center gap-2">
                {mode === "structured" && invoiceSettings?.invoice_logo && logo !== invoiceSettings.invoice_logo && (
                  <button
                    type="button"
                    onClick={() => setLogo(invoiceSettings.invoice_logo || "")}
                    className="text-xs text-accent hover:underline font-medium"
                  >
                    Use Invoice Logo
                  </button>
                )}
                {logo && (
                  <button
                    type="button"
                    onClick={() => setLogo("")}
                    className="text-xs text-rose-600 hover:underline inline-flex items-center gap-1"
                  >
                    <Trash2 className="w-3 h-3" /> Clear
                  </button>
                )}
              </div>
            </div>

            <div className="flex flex-col sm:flex-row gap-2">
              <input
                type="url"
                value={logo}
                onChange={(e) => setLogo(e.target.value)}
                placeholder={
                  mode === "structured" && invoiceSettings?.invoice_logo
                    ? "Using Invoice Logo automatically (or paste custom URL)"
                    : "https://... or upload image"
                }
                className="input flex-1 text-xs"
              />
              <label className="btn btn-secondary inline-flex items-center justify-center gap-1.5 cursor-pointer shrink-0">
                {uploading ? <Loader2 className="w-4 h-4 animate-spin" /> : <UploadCloud className="w-4 h-4" />}
                <span>{uploading ? "Uploading..." : "Upload"}</span>
                <input type="file" accept="image/*" onChange={handleUploadImage} className="hidden" />
              </label>
            </div>
          </div>

          {/* Accent color + Tagline */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-1.5">
              <label className="label">Brand Accent Color</label>
              <div className="flex items-center gap-2 flex-wrap">
                <input
                  type="color"
                  value={accentColor}
                  onChange={(e) => setAccentColor(e.target.value)}
                  className="h-9 w-11 rounded border border-line bg-paper p-0.5 cursor-pointer"
                />
                <input
                  type="text"
                  value={accentColor}
                  onChange={(e) => setAccentColor(e.target.value)}
                  className="input w-24 font-mono text-xs"
                />
                <div className="flex items-center gap-1">
                  {PRESET_COLORS.map((c) => (
                    <button
                      key={c}
                      type="button"
                      onClick={() => setAccentColor(c)}
                      style={{ background: c }}
                      title={c}
                      className="w-5 h-5 rounded-full border border-black/15 cursor-pointer"
                    />
                  ))}
                </div>
              </div>
            </div>

            {mode === "structured" && (
              <div className="space-y-1.5">
                <label className="label">Header Tagline (Optional)</label>
                <input
                  type="text"
                  value={tagline}
                  onChange={(e) => setTagline(e.target.value)}
                  placeholder="e.g. Digital Marketing & Creative Studio"
                  className="input text-xs"
                />
              </div>
            )}
          </div>

          {/* Default Signature */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <label className="label mb-0">Default Sign-off / Signature</label>
              <div className="flex items-center gap-1.5 text-[11px]">
                <button
                  type="button"
                  onClick={() => setSignature((s) => `${s}${s ? "\n" : ""}{{user_name}}`)}
                  className="px-2 py-0.5 rounded bg-bone border border-line text-ink-2 hover:text-ink"
                >
                  + {"{{user_name}}"}
                </button>
                <button
                  type="button"
                  onClick={() => setSignature((s) => `${s}${s ? "\n" : ""}{{company_name}}`)}
                  className="px-2 py-0.5 rounded bg-bone border border-line text-ink-2 hover:text-ink"
                >
                  + {"{{company_name}}"}
                </button>
              </div>
            </div>
            <textarea
              rows={3}
              value={signature}
              onChange={(e) => setSignature(e.target.value)}
              placeholder={"Warm regards,\n{{user_name}}\n{{company_name}}"}
              className="input resize-none text-xs"
            />
          </div>

          {/* Footer */}
          <div className="space-y-1.5">
            <label className="label">Footer Line (Leave blank to auto-use Business Address &amp; Website)</label>
            <textarea
              rows={2}
              value={footer}
              onChange={(e) => setFooter(e.target.value)}
              placeholder="e.g. BrandLumeo Marketing LLP · HiLite Business Park, Kozhikode · brandlumeo.com"
              className="input resize-none text-xs"
            />
          </div>
        </div>

        {/* Right Live Preview & Test Email */}
        <div className="xl:col-span-6 space-y-4">
          <div className="bg-paper border border-line rounded-xl p-4 sm:p-5 space-y-4">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-sm font-semibold text-ink">
                <FileText className="w-4 h-4 text-accent" />
                Live Email Letterpad Preview
              </div>
              <span
                className={`text-[11px] font-medium px-2.5 py-0.5 rounded-full border ${
                  enabled
                    ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                    : "bg-stone-100 text-stone-600 border-stone-200"
                }`}
              >
                {enabled ? "Active on CRM Emails" : "Disabled (Turn toggle on to preload)"}
              </span>
            </div>

            <EmailLetterpadFrame
              company={company}
              mode={mode}
              logoUrl={previewLogo}
              accentColor={accentColor}
              tagline={tagline}
              signature={signature}
              footer={footer}
              senderName={senderName}
            >
              <div className="space-y-2.5 text-[13.5px] leading-relaxed text-[#231F1B]">
                <p>Dear Abhishek,</p>
                <p>
                  Thank you for connecting with <strong>{company?.name || "us"}</strong>. Please find our updated
                  project details attached for your review.
                </p>
                <p>Let us know if you&apos;d like to schedule a quick call.</p>
              </div>
            </EmailLetterpadFrame>

            {/* Test Send Bar */}
            <div className="pt-3 border-t border-line flex flex-col sm:flex-row gap-2 sm:items-center">
              <input
                type="email"
                value={testEmail}
                onChange={(e) => setTestEmail(e.target.value)}
                placeholder="Send preview email to..."
                className="input flex-1 text-xs"
              />
              <button
                type="button"
                onClick={handleSendTest}
                disabled={testing || saveMut.isPending}
                className="btn btn-secondary inline-flex items-center justify-center gap-1.5 shrink-0 text-xs"
              >
                {testing ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
                Save &amp; Send Test Mail
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
