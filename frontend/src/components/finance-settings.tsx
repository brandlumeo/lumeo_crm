"use client";

import { useState, useEffect, useRef } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { 
  DollarSign, Loader2, CheckCircle, XCircle, Shield, 
  FileText, Hash, Percent, CalendarDays, Wallet, Image, AlignLeft, Users, Settings2, Bell, Grid, Plus, Trash2, Edit2, LayoutDashboard, Cloud, UploadCloud, Link as LinkIcon, Check, AlertTriangle
} from "lucide-react";
import { useCurrentCompany, useCurrentUser, useInvoiceSettings, useUpdateInvoiceSettings, usePaymentMethods, useCreatePaymentMethod, useUpdatePaymentMethod, useDeletePaymentMethod, useUpdateCompany, useUnits, useCreateUnit, useUpdateUnit, useDeleteUnit } from "@/lib/queries";
import { uploadAttachment } from "@/lib/api";
import { PaymentQrSettings } from "@/components/payment-qr-settings";
import { cn } from "@/lib/utils";

export function FinanceSettingsForm() {
  const { data: company } = useCurrentCompany();
  const { data: user } = useCurrentUser();
  const { data: invoiceSettings, isLoading: settingsLoading } = useInvoiceSettings();
  const { data: paymentMethods, isLoading: paymentMethodsLoading } = usePaymentMethods();
  const updateSettingsMutation = useUpdateInvoiceSettings();

  const { data: unitsData, isLoading: unitsLoading } = useUnits();
  const units = Array.isArray(unitsData) ? unitsData : (unitsData as any)?.results || [];
  const createUnitMutation = useCreateUnit();
  const updateUnitMutation = useUpdateUnit();
  const deleteUnitMutation = useDeleteUnit();
  const deletePaymentMethodMutation = useDeletePaymentMethod();

  const [activeTab, setActiveTab] = useState("general"); // general, template, prefix, units, quickbooks, payment
  
  const [newUnitName, setNewUnitName] = useState("");
  const [unitError, setUnitError] = useState("");
  const [editingUnitId, setEditingUnitId] = useState<number | null>(null);
  const [editingUnitName, setEditingUnitName] = useState("");
  const newUnitInputRef = useRef<HTMLInputElement>(null);
  const [deleteConfirm, setDeleteConfirm] = useState<{ isOpen: boolean, type: 'unit' | 'payment_method' | null, id: number | null, title: string, message: string }>({ isOpen: false, type: null, id: null, title: '', message: '' });
  // General Settings
  const [defaultTaxRate, setDefaultTaxRate] = useState("0.00");
  const [invoiceLogo, setInvoiceLogo] = useState("");
  const [authorisedSignatory, setAuthorisedSignatory] = useState("");
  const [invoiceLanguage, setInvoiceLanguage] = useState("en");
  const [dueAfterDays, setDueAfterDays] = useState(15);
  const [sendReminderBefore, setSendReminderBefore] = useState(0);
  const [sendReminderAfter, setSendReminderAfter] = useState(3);
  
  const [showTaxNumber, setShowTaxNumber] = useState(false);
  const [showHsnSac, setShowHsnSac] = useState(false);
  const [showTaxCalcMessage, setShowTaxCalcMessage] = useState(false);
  const [showStatus, setShowStatus] = useState(true);
  const [showAuthSignatory, setShowAuthSignatory] = useState(false);
  
  const [showClientName, setShowClientName] = useState(true);
  const [showClientCompany, setShowClientCompany] = useState(true);
  const [showClientEmail, setShowClientEmail] = useState(true);
  const [showClientPhone, setShowClientPhone] = useState(true);
  const [showClientAddress, setShowClientAddress] = useState(true);
  const [showProject, setShowProject] = useState(true);
  
  const [invoiceTerms, setInvoiceTerms] = useState("Thank you for your business.");
  const [invoiceOtherInfo, setInvoiceOtherInfo] = useState("");

  // Prefix Settings
  const [invoicePrefix, setInvoicePrefix] = useState("INV");
  const [invoiceSeparator, setInvoiceSeparator] = useState("-");
  const [invoiceDigits, setInvoiceDigits] = useState(5);

  const [estimatePrefix, setEstimatePrefix] = useState("EST");
  const [estimateSeparator, setEstimateSeparator] = useState("-");
  const [estimateDigits, setEstimateDigits] = useState(5);

  const [creditNotePrefix, setCreditNotePrefix] = useState("CN");
  const [creditNoteSeparator, setCreditNoteSeparator] = useState("-");
  const [creditNoteDigits, setCreditNoteDigits] = useState(5);

  const [orderPrefix, setOrderPrefix] = useState("ORD");
  const [orderSeparator, setOrderSeparator] = useState("-");
  const [orderDigits, setOrderDigits] = useState(5);

  const [poPrefix, setPoPrefix] = useState("PO");
  const [poSeparator, setPoSeparator] = useState("-");
  const [poDigits, setPoDigits] = useState(5);
  const [poTerms, setPoTerms] = useState("Standard purchase order terms apply.");
  const [poDeliveryAddress, setPoDeliveryAddress] = useState("");

  // Template Settings
  const [invoiceTemplate, setInvoiceTemplate] = useState("template1");
  const [templateAccentColor, setTemplateAccentColor] = useState("#4F46E5");
  const [templateFontFamily, setTemplateFontFamily] = useState("Inter");
  const [templateScale, setTemplateScale] = useState("Standard");
  const [footerText, setFooterText] = useState("Thank you for your business.");

  // Company & Bank Details
  const [companyTaxId, setCompanyTaxId] = useState("");
  const [companyRegistrationNumber, setCompanyRegistrationNumber] = useState("");
  const [bankName, setBankName] = useState("");
  const [bankAccountName, setBankAccountName] = useState("");
  const [bankAccountNumber, setBankAccountNumber] = useState("");
  const [bankRoutingNumber, setBankRoutingNumber] = useState("");

  // Quickbooks Settings
  const [quickbooksSyncStatus, setQuickbooksSyncStatus] = useState(false);

  // Payment Gateways Settings
  const [stripePublicKey, setStripePublicKey] = useState("");
  const [stripeSecretKey, setStripeSecretKey] = useState("");
  const [paypalClientId, setPaypalClientId] = useState("");
  const [paypalSecret, setPaypalSecret] = useState("");
  const [razorpayKeyId, setRazorpayKeyId] = useState("");
  const [razorpayKeySecret, setRazorpayKeySecret] = useState("");

  const updateCompanyMutation = useUpdateCompany();

  const isAdmin = user?.role === "owner" || user?.role === "admin";
  const [msg, setMsg] = useState<{ type: "success" | "error"; text: string } | null>(null);

  useEffect(() => {
    if (invoiceSettings) {
      setDefaultTaxRate(invoiceSettings.default_tax_rate ?? "0.00");
      setInvoiceTemplate(invoiceSettings.template_id ?? "template1");
      setInvoiceLogo(invoiceSettings.invoice_logo ?? "");
      setAuthorisedSignatory(invoiceSettings.authorised_signatory_signature ?? "");
      setInvoiceLanguage(invoiceSettings.language ?? "en");
      setDueAfterDays(invoiceSettings.invoice_due_after_days ?? 15);
      setSendReminderBefore(invoiceSettings.send_reminder_before_days ?? 0);
      setSendReminderAfter(invoiceSettings.send_reminder_after_days ?? 3);
      setShowTaxNumber(invoiceSettings.show_sender_tax_number ?? false);
      setShowHsnSac(invoiceSettings.show_hsn_sac_code ?? false);
      setShowTaxCalcMessage(invoiceSettings.show_tax_calculation_message ?? false);
      setShowStatus(invoiceSettings.show_status_on_invoice ?? true);
      setShowAuthSignatory(invoiceSettings.show_authorised_signatory ?? false);
      setShowClientName(invoiceSettings.show_client_name ?? true);
      setShowClientCompany(invoiceSettings.show_client_company_name ?? true);
      setShowClientEmail(invoiceSettings.show_client_email ?? true);
      setShowClientPhone(invoiceSettings.show_client_phone ?? true);
      setShowClientAddress(invoiceSettings.show_client_address ?? true);
      setShowProject(invoiceSettings.show_project_on_invoice ?? true);
      setInvoiceTerms(invoiceSettings.invoice_terms ?? "Thank you for your business.");
      setInvoiceOtherInfo(invoiceSettings.invoice_other_information ?? "");
      setQuickbooksSyncStatus(invoiceSettings.quickbooks_sync_status ?? false);

      setInvoicePrefix(invoiceSettings.invoice_prefix ?? "INV");
      setInvoiceSeparator(invoiceSettings.invoice_separator ?? "-");
      setInvoiceDigits(invoiceSettings.invoice_digits ?? 5);

      setEstimatePrefix(invoiceSettings.estimate_prefix ?? "EST");
      setEstimateSeparator(invoiceSettings.estimate_separator ?? "-");
      setEstimateDigits(invoiceSettings.estimate_digits ?? 5);

      setCreditNotePrefix(invoiceSettings.credit_note_prefix ?? "CN");
      setCreditNoteSeparator(invoiceSettings.credit_note_separator ?? "-");
      setCreditNoteDigits(invoiceSettings.credit_note_digits ?? 5);

      setOrderPrefix(invoiceSettings.order_prefix ?? "ORD");
      setOrderSeparator(invoiceSettings.order_separator ?? "-");
      setOrderDigits(invoiceSettings.order_digits ?? 5);

      setPoPrefix(invoiceSettings.purchase_order_prefix ?? "PO");
      setPoSeparator(invoiceSettings.purchase_order_separator ?? "-");
      setPoDigits(invoiceSettings.purchase_order_digits ?? 5);
      setPoTerms(invoiceSettings.purchase_order_terms ?? "Standard purchase order terms apply.");
      setPoDeliveryAddress(invoiceSettings.purchase_order_default_delivery_address ?? "");
      
      setTemplateAccentColor(invoiceSettings.template_accent_color ?? "#4F46E5");
      setTemplateFontFamily(invoiceSettings.template_font_family ?? "Inter");
      setTemplateScale(invoiceSettings.template_scale ?? "Standard");
      setFooterText(invoiceSettings.footer_text ?? "Thank you for your business.");
      setCompanyTaxId(invoiceSettings.company_tax_id ?? "");
      setCompanyRegistrationNumber(invoiceSettings.company_registration_number ?? "");
      setBankName(invoiceSettings.bank_name ?? "");
      setBankAccountName(invoiceSettings.bank_account_name ?? "");
      setBankAccountNumber(invoiceSettings.bank_account_number ?? "");
      setBankRoutingNumber(invoiceSettings.bank_routing_number ?? "");
    }
    
    if (company) {
      setStripePublicKey(company.stripe_public_key ?? "");
      setStripeSecretKey(company.stripe_secret_key ?? "");
      setPaypalClientId(company.paypal_client_id ?? "");
      setPaypalSecret(company.paypal_secret ?? "");
      setRazorpayKeyId(company.razorpay_key_id ?? "");
      setRazorpayKeySecret(company.razorpay_key_secret ?? "");
    }
  }, [invoiceSettings, company]);

  if (!company || settingsLoading) return (
    <div className="flex flex-col items-center justify-center py-12 text-muted animate-pulse">
      <Loader2 className="w-8 h-8 animate-spin mb-4 text-ink/40" />
      <div className="text-sm font-medium tracking-wide uppercase">Loading settings...</div>
    </div>
  );

  const handleSave = () => {
    if (!invoiceSettings?.id) return;
    
    updateSettingsMutation.mutate({
      id: invoiceSettings.id,
      data: {
        default_tax_rate: defaultTaxRate,
        template_id: invoiceTemplate,
        invoice_logo: invoiceLogo,
        authorised_signatory_signature: authorisedSignatory,
        language: invoiceLanguage,
        invoice_due_after_days: dueAfterDays,
        send_reminder_before_days: sendReminderBefore,
        send_reminder_after_days: sendReminderAfter,
        show_sender_tax_number: showTaxNumber,
        show_hsn_sac_code: showHsnSac,
        show_tax_calculation_message: showTaxCalcMessage,
        show_status_on_invoice: showStatus,
        show_authorised_signatory: showAuthSignatory,
        show_client_name: showClientName,
        show_client_company_name: showClientCompany,
        show_client_email: showClientEmail,
        show_client_phone: showClientPhone,
        show_client_address: showClientAddress,
        show_project_on_invoice: showProject,
        invoice_terms: invoiceTerms,
        invoice_other_information: invoiceOtherInfo,
        quickbooks_sync_status: quickbooksSyncStatus,
        
        template_accent_color: templateAccentColor,
        template_font_family: templateFontFamily,
        template_scale: templateScale,
        footer_text: footerText,
        company_tax_id: companyTaxId,
        company_registration_number: companyRegistrationNumber,
        bank_name: bankName,
        bank_account_name: bankAccountName,
        bank_account_number: bankAccountNumber,
        bank_routing_number: bankRoutingNumber,

        invoice_prefix: invoicePrefix,
        invoice_separator: invoiceSeparator,
        invoice_digits: invoiceDigits,

        estimate_prefix: estimatePrefix,
        estimate_separator: estimateSeparator,
        estimate_digits: estimateDigits,

        credit_note_prefix: creditNotePrefix,
        credit_note_separator: creditNoteSeparator,
        credit_note_digits: creditNoteDigits,

        order_prefix: orderPrefix,
        order_separator: orderSeparator,
        order_digits: orderDigits,
        purchase_order_prefix: poPrefix,
        purchase_order_separator: poSeparator,
        purchase_order_digits: poDigits,
        purchase_order_terms: poTerms,
        purchase_order_default_delivery_address: poDeliveryAddress,
      }
    }, {
      onSuccess: () => {
        // Also update company settings (payment gateways)
        updateCompanyMutation.mutate({
          stripe_public_key: stripePublicKey,
          stripe_secret_key: stripeSecretKey,
          paypal_client_id: paypalClientId,
          paypal_secret: paypalSecret,
          razorpay_key_id: razorpayKeyId,
          razorpay_key_secret: razorpayKeySecret,
        }, {
          onSuccess: () => {
            setMsg({ type: "success", text: "Finance settings updated successfully." });
            setTimeout(() => setMsg(null), 4000);
          }
        });
      },
      onError: () => {
        setMsg({ type: "error", text: "Failed to update finance settings. Please try again." });
      }
    });
  };

  const handleUploadLogo = async (e: React.ChangeEvent<HTMLInputElement>) => {
    if (!e.target.files || !e.target.files[0]) return;
    const file = e.target.files[0];
    const formData = new FormData();
    formData.append("file", file);
    try {
      setMsg({ type: "success", text: "Uploading logo..." });
      const attachment = await uploadAttachment(formData);
      setInvoiceLogo(attachment.file_url);
      setMsg({ type: "success", text: "Logo uploaded successfully. Make sure to click Save Settings." });
      setTimeout(() => setMsg(null), 4000);
    } catch (err) {
      setMsg({ type: "error", text: "Failed to upload logo." });
    }
  };

  const handleUploadSignature = async (e: React.ChangeEvent<HTMLInputElement>) => {
    if (!e.target.files || !e.target.files[0]) return;
    const file = e.target.files[0];
    const formData = new FormData();
    formData.append("file", file);
    try {
      setMsg({ type: "success", text: "Uploading signature..." });
      const attachment = await uploadAttachment(formData);
      setAuthorisedSignatory(attachment.file_url);
      setMsg({ type: "success", text: "Signature uploaded successfully. Make sure to click Save Settings." });
      setTimeout(() => setMsg(null), 4000);
    } catch (error) {
      setMsg({ type: "error", text: "Failed to upload authorised signatory." });
    }
  };

  const handleAddUnit = () => {
    setUnitError("");
    if (!newUnitName.trim()) return;
    
    const nameLower = newUnitName.trim().toLowerCase();
    if (units.some((u: any) => u.name.toLowerCase() === nameLower)) {
      setUnitError("A unit with this name already exists.");
      return;
    }

    createUnitMutation.mutate({ name: newUnitName.trim(), is_default: false }, {
      onSuccess: () => {
        setNewUnitName("");
        setUnitError("");
      },
      onError: (err: any) => {
        setUnitError(err?.response?.data?.name?.[0] || "Failed to add unit.");
      }
    });
  };

  const handleUpdateUnit = (id: number) => {
    setUnitError("");
    if (!editingUnitName.trim()) return;
    
    const nameLower = editingUnitName.trim().toLowerCase();
    if (units.some((u: any) => u.id !== id && u.name.toLowerCase() === nameLower)) {
      alert("A unit with this name already exists.");
      return;
    }

    updateUnitMutation.mutate({ id, data: { name: editingUnitName.trim() } }, {
      onSuccess: () => {
        setEditingUnitId(null);
        setEditingUnitName("");
      },
      onError: (err: any) => {
        alert(err?.response?.data?.name?.[0] || "Failed to update unit.");
      }
    });
  };

  const handleDeleteUnit = (id: number) => {
    setDeleteConfirm({
      isOpen: true,
      type: 'unit',
      id: id,
      title: 'Delete Unit Type',
      message: 'Are you sure you want to delete this unit type? Existing invoice line items will retain the old unit label as static text.'
    });
  };

  const generatePreview = (prefix: string, separator: string, digits: number) => {
    const year = new Date().getFullYear();
    let cleanPrefix = (prefix || "")
      .replace(/\{YYYY\}/g, String(year))
      .replace(/\{YY\}/g, String(year).slice(-2));
    if (separator && cleanPrefix.endsWith(separator)) {
      cleanPrefix = cleanPrefix.slice(0, -separator.length);
    }
    return `${cleanPrefix}${separator}${"1".padStart(digits, "0")}`;
  };

  return (
    <div className="space-y-8 animate-fade-in pb-12">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-6 pb-6 border-b border-line sticky top-0 bg-bone/80 backdrop-blur-md z-10 -mx-6 px-6 pt-6 -mt-6">
        <div className="flex items-start gap-5">
          <div className="w-14 h-14 rounded-2xl bg-gradient-to-br from-emerald-500/20 to-teal-500/10 flex items-center justify-center border border-emerald-500/20 shadow-inner shrink-0">
            <DollarSign className="w-7 h-7 text-emerald-600" />
          </div>
          <div>
            <h3 className="text-2xl font-bold text-ink tracking-tight mb-1">Finance & Invoicing</h3>
            <p className="text-[14px] text-muted max-w-lg leading-relaxed">
              Configure defaults, invoice appearance, and communication preferences.
            </p>
          </div>
        </div>
        
        {isAdmin && activeTab !== "payment" && (
          <button
            onClick={handleSave}
            disabled={updateSettingsMutation.isPending || updateCompanyMutation.isPending}
            className={cn(
              "btn px-6 py-2.5 rounded-xl shadow-sm hover:shadow transition-all duration-200 flex items-center gap-2",
              (updateSettingsMutation.isPending || updateCompanyMutation.isPending) ? "btn-secondary opacity-70" : "btn-primary bg-emerald-600 hover:bg-emerald-700 text-white border-transparent"
            )}
          >
            {(updateSettingsMutation.isPending || updateCompanyMutation.isPending) ? (
              <><Loader2 className="w-4 h-4 animate-spin" /> Saving...</>
            ) : (
              <><CheckCircle className="w-4 h-4" /> Save Settings</>
            )}
          </button>
        )}
      </div>

      {!isAdmin && (
        <div className="bg-amber-50 text-amber-800 border border-amber-200/60 rounded-xl p-4 text-[13.5px] flex gap-3 shadow-sm items-center">
          <Shield className="w-5 h-5 shrink-0 text-amber-600" />
          <span className="font-medium">Read-only access: Only Owners and Admins can modify finance settings.</span>
        </div>
      )}

      {msg && (
        <div className={`flex items-center gap-3 text-[13.5px] font-medium rounded-xl px-5 py-4 shadow-sm animate-rise ${
          msg.type === "success" 
            ? "bg-emerald-50 text-emerald-800 border border-emerald-200/60" 
            : "bg-rose-50 text-rose-800 border border-rose-200/60"
        }`}>
          {msg.type === "success" ? <CheckCircle className="w-5 h-5" /> : <XCircle className="w-5 h-5" />}
          {msg.text}
        </div>
      )}

      {/* Tabs */}
      <div className="flex overflow-x-auto hide-scrollbar gap-2 border-b border-line pb-px">
        {[
          { id: "general", label: "Invoice Settings", icon: Settings2 },
          { id: "template", label: "Invoice Template", icon: LayoutDashboard },
          { id: "prefix", label: "Prefix Settings", icon: Hash },
          { id: "units", label: "Units", icon: Grid },
          { id: "quickbooks", label: "Quickbooks Settings", icon: Cloud },
          { id: "payment", label: "Invoice Payment Details", icon: Wallet },
        ].map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={cn(
              "flex items-center gap-2 px-5 py-3 text-[14px] font-medium whitespace-nowrap border-b-2 transition-colors duration-200",
              activeTab === tab.id 
                ? "border-ink text-ink bg-ink/5 rounded-t-xl" 
                : "border-transparent text-muted hover:text-ink hover:bg-bone/50 rounded-t-xl"
            )}
          >
            <tab.icon className="w-4 h-4" />
            {tab.label}
          </button>
        ))}
      </div>

      <div className="pt-2 pb-8">
        
        {/* TAB: GENERAL SETTINGS */}
        {activeTab === "general" && (
          <div className="space-y-8 animate-fade-in">
            {/* Payment Details & Branding */}
            <div className="bg-paper border border-line rounded-2xl shadow-sm p-6 md:p-8">
              <h4 className="text-[16px] font-semibold text-ink mb-6 pb-4 border-b border-line/50">Invoice Appearance</h4>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-8 mb-8">
                 <div className="space-y-1.5">
                    <label className="text-[13.5px] font-medium text-ink">Invoice Logo</label>
                    <label className="w-full h-32 border-2 border-dashed border-line rounded-xl flex flex-col items-center justify-center bg-bone/30 hover:bg-bone/50 transition-colors cursor-pointer text-muted relative overflow-hidden group">
                        <input type="file" accept="image/*" onChange={handleUploadLogo} disabled={!isAdmin} className="hidden" title="Upload Logo" />
                        {invoiceLogo ? (
                          <img src={invoiceLogo} alt="Logo" className="object-contain w-full h-full p-2" />
                        ) : (
                          <>
                            <Image className="w-8 h-8 mb-2 opacity-50 group-hover:scale-110 transition-transform" />
                            <span className="text-[13px] font-medium">Choose a file</span>
                          </>
                        )}
                    </label>
                 </div>
                 <div className="space-y-1.5">
                    <label className="text-[13.5px] font-medium text-ink">Authorised Signature</label>
                    <label className="w-full h-32 border-2 border-dashed border-line rounded-xl flex flex-col items-center justify-center bg-bone/30 hover:bg-bone/50 transition-colors cursor-pointer text-muted relative overflow-hidden group">
                        <input type="file" accept="image/*" onChange={handleUploadSignature} disabled={!isAdmin} className="hidden" title="Upload Signature" />
                        {authorisedSignatory ? (
                          <img src={authorisedSignatory} alt="Signature" className="object-contain w-full h-full p-2" />
                        ) : (
                          <>
                            <Image className="w-8 h-8 mb-2 opacity-50 group-hover:scale-110 transition-transform" />
                            <span className="text-[13px] font-medium">Choose a file</span>
                          </>
                        )}
                    </label>
                 </div>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
                 <div className="space-y-1.5">
                    <label className="text-[13.5px] font-medium text-ink">Language</label>
                    <select
                        value={invoiceLanguage}
                        onChange={(e) => setInvoiceLanguage(e.target.value)}
                        disabled={!isAdmin}
                        className="input w-full h-11 bg-bone/30 focus:bg-paper"
                    >
                        <option value="en">English</option>
                        <option value="es">Spanish</option>
                        <option value="fr">French</option>
                    </select>
                 </div>
                 <div className="space-y-1.5">
                    <label className="text-[13.5px] font-medium text-ink">Due after <span className="text-rose-500">*</span></label>
                    <div className="relative">
                        <input
                            type="number"
                            value={dueAfterDays}
                            onChange={(e) => setDueAfterDays(Number(e.target.value))}
                            disabled={!isAdmin}
                            className="input w-full h-11 bg-bone/30 focus:bg-paper pr-16"
                        />
                        <span className="absolute right-3 top-1/2 -translate-y-1/2 text-[13px] text-muted font-medium bg-paper px-2 py-0.5 rounded border border-line">Day(s)</span>
                    </div>
                 </div>
              </div>
            </div>

            {/* Automation & Visibility */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
              <div className="bg-paper border border-line rounded-2xl shadow-sm p-6 md:p-8">
                <h4 className="text-[16px] font-semibold text-ink mb-6 pb-4 border-b border-line/50">Reminders & Fields</h4>
                <div className="grid grid-cols-2 gap-4 mb-8">
                    <div className="space-y-1.5">
                        <label className="text-[13.5px] font-medium text-ink">Send Reminder Before</label>
                        <div className="relative">
                            <input
                                type="number"
                                value={sendReminderBefore}
                                onChange={(e) => setSendReminderBefore(Number(e.target.value))}
                                disabled={!isAdmin}
                                className="input w-full h-11 bg-bone/30 focus:bg-paper pr-16"
                            />
                            <span className="absolute right-2 top-1/2 -translate-y-1/2 text-[12px] text-muted font-medium">Day(s)</span>
                        </div>
                    </div>
                    <div className="space-y-1.5">
                        <label className="text-[13.5px] font-medium text-ink">Send Reminder After</label>
                        <div className="relative">
                            <input
                                type="number"
                                value={sendReminderAfter}
                                onChange={(e) => setSendReminderAfter(Number(e.target.value))}
                                disabled={!isAdmin}
                                className="input w-full h-11 bg-bone/30 focus:bg-paper pr-16"
                            />
                            <span className="absolute right-2 top-1/2 -translate-y-1/2 text-[12px] text-muted font-medium">Day(s)</span>
                        </div>
                    </div>
                </div>
                <div className="grid grid-cols-2 gap-x-4 gap-y-5">
                    <ToggleSwitch label="Show Tax number" checked={showTaxNumber} onChange={setShowTaxNumber} disabled={!isAdmin} />
                    <ToggleSwitch label="Hsn/Sac Code Show" checked={showHsnSac} onChange={setShowHsnSac} disabled={!isAdmin} />
                    <ToggleSwitch label="Show Status" checked={showStatus} onChange={setShowStatus} disabled={!isAdmin} />
                    <ToggleSwitch label="Show Authorised Signatory" checked={showAuthSignatory} onChange={setShowAuthSignatory} disabled={!isAdmin} />
                    <div className="col-span-2">
                        <ToggleSwitch label="Show tax calculation message" checked={showTaxCalcMessage} onChange={setShowTaxCalcMessage} disabled={!isAdmin} />
                    </div>
                </div>
              </div>

              <div className="bg-paper border border-line rounded-2xl shadow-sm p-6 md:p-8">
                <h4 className="text-[16px] font-semibold text-ink mb-6 pb-4 border-b border-line/50">Client Info To Show</h4>
                <div className="grid grid-cols-2 gap-y-5 gap-x-4">
                    <ToggleSwitch label="Client Name" checked={showClientName} onChange={setShowClientName} disabled={!isAdmin} />
                    <ToggleSwitch label="Client Email" checked={showClientEmail} onChange={setShowClientEmail} disabled={!isAdmin} />
                    <ToggleSwitch label="Client Phone" checked={showClientPhone} onChange={setShowClientPhone} disabled={!isAdmin} />
                    <ToggleSwitch label="Company Name" checked={showClientCompany} onChange={setShowClientCompany} disabled={!isAdmin} />
                    <ToggleSwitch label="Client Address" checked={showClientAddress} onChange={setShowClientAddress} disabled={!isAdmin} />
                    <ToggleSwitch label="Show Project on invoice" checked={showProject} onChange={setShowProject} disabled={!isAdmin} />
                </div>
              </div>
            </div>
            
            {/* Default Terms */}
            <div className="bg-paper border border-line rounded-2xl shadow-sm p-6 md:p-8 mt-8">
                <h4 className="text-[16px] font-semibold text-ink mb-6 pb-4 border-b border-line/50">Default Document Terms</h4>
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
                    <div className="space-y-1.5">
                        <label className="text-[13.5px] font-medium text-ink">Default Invoice Terms</label>
                        <textarea
                            value={invoiceTerms}
                            onChange={(e) => setInvoiceTerms(e.target.value)}
                            disabled={!isAdmin}
                            placeholder="e.g. Net 30, Payment due on receipt..."
                            className="input w-full min-h-[100px] bg-bone/30 focus:bg-paper"
                        />
                        <p className="text-xs text-muted mt-1">These terms will automatically be applied to new Invoices and Quotes.</p>
                    </div>
                    <div className="space-y-1.5">
                        <label className="text-[13.5px] font-medium text-ink">Default Purchase Order Terms</label>
                        <textarea
                            value={poTerms}
                            onChange={(e) => setPoTerms(e.target.value)}
                            disabled={!isAdmin}
                            placeholder="e.g. Standard purchase order terms apply."
                            className="input w-full min-h-[100px] bg-bone/30 focus:bg-paper"
                        />
                        <p className="text-xs text-muted mt-1">These terms will automatically be applied to new Purchase Orders.</p>
                    </div>
                </div>
            </div>
            
            {/* Premium Template Info */}
            <div className="bg-paper border border-line rounded-2xl shadow-sm p-6 md:p-8 mt-8">
                <h4 className="text-[16px] font-semibold text-ink mb-6 pb-4 border-b border-line/50">Company & Bank Details (For Premium Templates)</h4>
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
                    <div className="space-y-5">
                        <div className="space-y-1.5">
                            <label className="text-[13.5px] font-medium text-ink">Company Tax ID / VAT Number</label>
                            <input
                                type="text"
                                value={companyTaxId}
                                onChange={(e) => setCompanyTaxId(e.target.value)}
                                disabled={!isAdmin}
                                placeholder="e.g. GB123456789"
                                className="input w-full h-11 bg-bone/30 focus:bg-paper"
                            />
                        </div>
                        <div className="space-y-1.5">
                            <label className="text-[13.5px] font-medium text-ink">Company Registration Number</label>
                            <input
                                type="text"
                                value={companyRegistrationNumber}
                                onChange={(e) => setCompanyRegistrationNumber(e.target.value)}
                                disabled={!isAdmin}
                                placeholder="e.g. 01234567"
                                className="input w-full h-11 bg-bone/30 focus:bg-paper"
                            />
                        </div>
                    </div>
                    <div className="space-y-5">
                        <div className="grid grid-cols-2 gap-4">
                            <div className="space-y-1.5">
                                <label className="text-[13.5px] font-medium text-ink">Bank Name</label>
                                <input
                                    type="text"
                                    value={bankName}
                                    onChange={(e) => setBankName(e.target.value)}
                                    disabled={!isAdmin}
                                    placeholder="e.g. Chase Bank"
                                    className="input w-full h-11 bg-bone/30 focus:bg-paper"
                                />
                            </div>
                            <div className="space-y-1.5">
                                <label className="text-[13.5px] font-medium text-ink">Account Name</label>
                                <input
                                    type="text"
                                    value={bankAccountName}
                                    onChange={(e) => setBankAccountName(e.target.value)}
                                    disabled={!isAdmin}
                                    placeholder="e.g. Acme Corp"
                                    className="input w-full h-11 bg-bone/30 focus:bg-paper"
                                />
                            </div>
                        </div>
                        <div className="grid grid-cols-2 gap-4">
                            <div className="space-y-1.5">
                                <label className="text-[13.5px] font-medium text-ink">Account Number</label>
                                <input
                                    type="text"
                                    value={bankAccountNumber}
                                    onChange={(e) => setBankAccountNumber(e.target.value)}
                                    disabled={!isAdmin}
                                    className="input w-full h-11 bg-bone/30 focus:bg-paper"
                                />
                            </div>
                            <div className="space-y-1.5">
                                <label className="text-[13.5px] font-medium text-ink">Routing / SWIFT Code</label>
                                <input
                                    type="text"
                                    value={bankRoutingNumber}
                                    onChange={(e) => setBankRoutingNumber(e.target.value)}
                                    disabled={!isAdmin}
                                    className="input w-full h-11 bg-bone/30 focus:bg-paper"
                                />
                            </div>
                        </div>
                    </div>
                </div>
            </div>
          </div>
        )}

        {/* TAB: TEMPLATES */}
        {activeTab === "template" && (
          <div className="bg-paper border border-line rounded-2xl shadow-sm p-6 md:p-8 animate-fade-in">
            <h4 className="text-[16px] font-semibold text-ink mb-6 pb-4 border-b border-line/50">Invoice Template</h4>
            <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-5 gap-6">
              {[
                { id: "template1", name: "Modern Blue" },
                { id: "template2", name: "Classic Minimal" },
                { id: "template3", name: "Bold Accent" },
                { id: "template4", name: "Edge Sidebar" },
                { id: "template5", name: "Clean Corporate" },
              ].map((template) => (
                <div 
                  key={template.id}
                  onClick={() => isAdmin && setInvoiceTemplate(template.id)}
                  className={cn(
                    "cursor-pointer rounded-2xl border-2 transition-all p-3 flex flex-col items-center gap-4 group",
                    !isAdmin && "opacity-70 cursor-not-allowed",
                    invoiceTemplate === template.id 
                      ? "border-ink bg-ink/5 shadow-md shadow-brand/10 ring-4 ring-ink/10" 
                      : "border-transparent bg-bone/30 hover:bg-bone/60"
                  )}
                >
                  <div className="w-full aspect-[1/1.4] bg-paper border border-line/60 rounded-xl overflow-hidden shadow-sm relative flex flex-col group-hover:-translate-y-1 transition-transform duration-300">
                     {/* Mock miniature template designs */}
                     {template.id === "template1" && (
                       <>
                         <div className="flex-1 p-3 space-y-3 bg-white">
                           <div className="w-1/3 h-2 bg-slate-800 rounded-sm" />
                           <div className="w-1/4 h-1 bg-slate-400 rounded-sm" />
                           <div className="w-full h-[1px] bg-line my-1" />
                           <div className="w-full h-10 bg-bone/40 rounded-sm border border-line" />
                         </div>
                       </>
                     )}
                     {template.id === "template2" && (
                       <div className="flex-1 p-4 space-y-4 bg-white font-serif">
                         <div className="w-1/4 h-2 bg-slate-800 rounded-sm mx-auto" />
                         <div className="w-full h-[1px] bg-slate-800" />
                         <div className="w-full h-8 bg-bone/40 rounded-sm border border-slate-200" />
                       </div>
                     )}
                     {template.id === "template3" && (
                       <div className="flex-1 bg-white flex flex-col relative">
                         <div className="absolute top-0 left-0 right-0 h-1 bg-accent" />
                         <div className="p-3 mt-1 space-y-2">
                            <div className="w-1/2 h-2 bg-slate-800 rounded-sm" />
                            <div className="w-full h-10 bg-bone/40 rounded-sm border border-line" />
                         </div>
                       </div>
                     )}
                     {template.id === "template4" && (
                       <div className="flex-1 flex bg-slate-50 relative">
                          <div className="absolute left-0 top-0 bottom-0 w-1 bg-slate-800" />
                          <div className="w-full pl-3 p-3 space-y-2 mt-1">
                             <div className="w-1/2 h-2 bg-slate-800 rounded-sm" />
                             <div className="w-full h-10 bg-white rounded-sm border border-line shadow-sm" />
                          </div>
                       </div>
                     )}
                     {template.id === "template5" && (
                       <div className="flex-1 bg-white shadow-inner p-3 flex flex-col">
                         <div className="flex justify-between mb-3">
                           <div className="w-1/3 h-2 bg-slate-800 rounded-sm" />
                           <div className="w-1/4 h-1.5 bg-slate-400 rounded-sm" />
                         </div>
                         <div className="w-full h-10 bg-slate-50/50 rounded-sm border border-slate-100 ring-1 ring-black/5" />
                       </div>
                     )}
                  </div>
                  <div className="flex items-center justify-between w-full px-1">
                    <span className={cn(
                        "text-[13.5px] font-semibold",
                        invoiceTemplate === template.id ? "text-ink" : "text-ink"
                    )}>
                        {template.name}
                    </span>
                    {invoiceTemplate === template.id && <CheckCircle className="w-4 h-4 text-ink" />}
                  </div>
                </div>
              ))}
            </div>
            
            <div className="mt-8 pt-8 border-t border-line/50 grid grid-cols-1 md:grid-cols-2 gap-8">
                <div className="space-y-5">
                    <h5 className="text-[14px] font-semibold text-ink">Template Style Customization</h5>
                    
                    <div className="space-y-1.5">
                        <label className="text-[13.5px] font-medium text-ink">Accent Color (Hex)</label>
                        <div className="flex items-center gap-3">
                            <input
                                type="color"
                                value={templateAccentColor}
                                onChange={(e) => setTemplateAccentColor(e.target.value)}
                                disabled={!isAdmin}
                                className="w-11 h-11 rounded cursor-pointer border-0 p-0"
                            />
                            <input
                                type="text"
                                value={templateAccentColor}
                                onChange={(e) => setTemplateAccentColor(e.target.value)}
                                disabled={!isAdmin}
                                className="input flex-1 h-11 bg-bone/30 focus:bg-paper"
                            />
                        </div>
                    </div>
                    
                    <div className="space-y-1.5">
                        <label className="text-[13.5px] font-medium text-ink">Primary Font</label>
                        <select
                            value={templateFontFamily}
                            onChange={(e) => setTemplateFontFamily(e.target.value)}
                            disabled={!isAdmin}
                            className="input w-full h-11 bg-bone/30 focus:bg-paper"
                        >
                            <option value="Inter">Inter (Modern & Clean)</option>
                            <option value="Roboto">Roboto (Classic)</option>
                            <option value="Outfit">Outfit (Geometric & Bold)</option>
                            <option value="serif">Serif (Traditional)</option>
                        </select>
                    </div>

                    <div className="space-y-1.5">
                        <label className="text-[13.5px] font-medium text-ink">Font Scaling</label>
                        <select
                            value={templateScale}
                            onChange={(e) => setTemplateScale(e.target.value)}
                            disabled={!isAdmin}
                            className="input w-full h-11 bg-bone/30 focus:bg-paper"
                        >
                            <option value="Small">Small</option>
                            <option value="Standard">Standard</option>
                            <option value="Large">Large (Best for high-res monitors)</option>
                        </select>
                    </div>
                </div>
                
                <div className="space-y-5">
                    <h5 className="text-[14px] font-semibold text-ink">Footer Settings</h5>
                    <div className="space-y-1.5">
                        <label className="text-[13.5px] font-medium text-ink">Global Footer Text</label>
                        <textarea
                            value={footerText}
                            onChange={(e) => setFooterText(e.target.value)}
                            disabled={!isAdmin}
                            rows={4}
                            className="input w-full bg-bone/30 focus:bg-paper resize-none py-3"
                            placeholder="e.g. Thank you for your business. Please remit payment within 15 days."
                        />
                        <p className="text-[12px] text-muted">This text will appear at the absolute bottom of every invoice page, below the totals.</p>
                    </div>
                </div>
            </div>
          </div>
        )}

        {/* TAB: PREFIX SETTINGS */}
        {activeTab === "prefix" && (
          <div className="bg-paper border border-line rounded-2xl shadow-sm p-6 md:p-8 animate-fade-in">
            <h4 className="text-[16px] font-semibold text-ink mb-6 pb-4 border-b border-line/50">Prefix Settings</h4>
            
            <div className="space-y-6">
                <PrefixRow 
                    title="Invoice"
                    prefix={invoicePrefix} setPrefix={setInvoicePrefix}
                    separator={invoiceSeparator} setSeparator={setInvoiceSeparator}
                    digits={invoiceDigits} setDigits={setInvoiceDigits}
                    isAdmin={isAdmin}
                    generatePreview={generatePreview}
                />
                <PrefixRow 
                    title="Estimate"
                    prefix={estimatePrefix} setPrefix={setEstimatePrefix}
                    separator={estimateSeparator} setSeparator={setEstimateSeparator}
                    digits={estimateDigits} setDigits={setEstimateDigits}
                    isAdmin={isAdmin}
                    generatePreview={generatePreview}
                />
                <PrefixRow 
                    title="Credit Note"
                    prefix={creditNotePrefix} setPrefix={setCreditNotePrefix}
                    separator={creditNoteSeparator} setSeparator={setCreditNoteSeparator}
                    digits={creditNoteDigits} setDigits={setCreditNoteDigits}
                    isAdmin={isAdmin}
                    generatePreview={generatePreview}
                />
                <PrefixRow 
                    title="Order"
                    prefix={orderPrefix} setPrefix={setOrderPrefix}
                    separator={orderSeparator} setSeparator={setOrderSeparator}
                    digits={orderDigits} setDigits={setOrderDigits}
                    isAdmin={isAdmin}
                    generatePreview={generatePreview}
                />
                <PrefixRow 
                    title="Purchase Order"
                    prefix={poPrefix} setPrefix={setPoPrefix}
                    separator={poSeparator} setSeparator={setPoSeparator}
                    digits={poDigits} setDigits={setPoDigits}
                    isAdmin={isAdmin}
                    generatePreview={generatePreview}
                />
            </div>
          </div>
        )}

        {/* TAB: UNITS */}
        {activeTab === "units" && (
          <div className="bg-paper border border-line rounded-2xl shadow-sm overflow-hidden animate-fade-in">
            <div className="p-6 md:p-8 flex items-center justify-between border-b border-line/50">
              <h4 className="text-[16px] font-semibold text-ink">Unit Types</h4>
              {isAdmin && (
                <button 
                  type="button"
                  onClick={(e) => {
                    e.preventDefault();
                    if (newUnitInputRef.current) {
                      newUnitInputRef.current.scrollIntoView({ behavior: "smooth", block: "center" });
                      // Add a small delay to allow scroll to complete before focusing and highlighting
                      setTimeout(() => {
                        newUnitInputRef.current?.focus();
                        // Optional visual cue: briefly flash the input border
                        newUnitInputRef.current?.style.setProperty("outline", "2px solid #8B5CF6");
                        setTimeout(() => {
                          if (newUnitInputRef.current) {
                            newUnitInputRef.current.style.removeProperty("outline");
                          }
                        }, 1000);
                      }, 300);
                    }
                  }}
                  className="btn btn-primary text-[13px] px-4 py-2 bg-ink hover:bg-ink/80 text-white rounded-lg flex items-center gap-2"
                >
                    <Plus className="w-4 h-4" /> Add Unit Type
                </button>
              )}
            </div>
            
            <div className="overflow-x-auto">
                <table className="w-full text-left text-[13.5px]">
                    <thead className="bg-bone/40 text-muted border-b border-line">
                        <tr>
                            <th className="px-6 py-4 font-medium w-16">#</th>
                            <th className="px-6 py-4 font-medium">Unit Type</th>
                            <th className="px-6 py-4 font-medium text-right">Action</th>
                        </tr>
                    </thead>
                    <tbody className="divide-y divide-line">
                        {unitsLoading ? (
                            <tr>
                                <td colSpan={3} className="px-6 py-8 text-center text-muted">
                                    <Loader2 className="w-5 h-5 animate-spin mx-auto mb-2 opacity-50" />
                                    Loading units...
                                </td>
                            </tr>
                        ) : units.length === 0 ? (
                            <tr>
                                <td colSpan={3} className="px-6 py-8 text-center text-muted">No unit types added yet.</td>
                            </tr>
                        ) : (
                            units.map((unit: any, i: number) => (
                                <tr key={unit.id} className="hover:bg-bone/20 transition-colors">
                                    <td className="px-6 py-4">{i + 1}</td>
                                    <td className="px-6 py-4 font-medium text-ink">
                                        {editingUnitId === unit.id ? (
                                            <input 
                                                type="text" 
                                                value={editingUnitName} 
                                                onChange={e => setEditingUnitName(e.target.value)}
                                                className="input h-8 text-sm px-2 w-32"
                                                autoFocus
                                            />
                                        ) : (
                                            unit.name
                                        )}
                                    </td>
                                    <td className="px-6 py-4 text-right">
                                        <div className="flex items-center justify-end gap-2">
                                            {editingUnitId === unit.id ? (
                                                <>
                                                    <button onClick={() => handleUpdateUnit(unit.id)} className="p-2 text-ink hover:bg-ink/10 rounded-lg transition-colors"><Check className="w-4 h-4" /></button>
                                                    <button onClick={() => { setEditingUnitId(null); setEditingUnitName(""); }} className="p-2 text-muted hover:bg-bone/30 rounded-lg transition-colors"><XCircle className="w-4 h-4" /></button>
                                                </>
                                            ) : (
                                                <>
                                                    <button onClick={() => { setEditingUnitId(unit.id); setEditingUnitName(unit.name); }} disabled={!isAdmin} className="p-2 text-muted hover:text-ink bg-bone/30 hover:bg-ink/10 rounded-lg transition-colors"><Edit2 className="w-4 h-4" /></button>
                                                    <button onClick={() => handleDeleteUnit(unit.id)} disabled={!isAdmin} className="p-2 text-muted hover:text-rose-600 bg-bone/30 hover:bg-rose-50 rounded-lg transition-colors"><Trash2 className="w-4 h-4" /></button>
                                                </>
                                            )}
                                        </div>
                                    </td>
                                </tr>
                            ))
                        )}
                        {isAdmin && (
                            <tr className="bg-bone/10">
                                <td className="px-6 py-4 text-muted"><Plus className="w-4 h-4" /></td>
                                <td className="px-6 py-4">
                                    <input 
                                        ref={newUnitInputRef}
                                        type="text" 
                                        value={newUnitName} 
                                        onChange={e => {
                                            setNewUnitName(e.target.value);
                                            if (unitError) setUnitError("");
                                        }}
                                        placeholder="Add new unit (e.g. Hours, Kg)"
                                        className={cn("input h-9 text-sm px-3 w-48 bg-white border-dashed", unitError ? "border-rose-500 focus:ring-rose-500" : "")}
                                        onKeyDown={(e) => {
                                            if (e.key === 'Enter') {
                                                e.preventDefault();
                                                handleAddUnit();
                                            }
                                        }}
                                    />
                                    {unitError && (
                                        <p className="text-xs text-rose-500 mt-1 font-medium">{unitError}</p>
                                    )}
                                </td>
                                <td className="px-6 py-4 text-right">
                                    <button 
                                        type="button"
                                        onClick={(e) => { e.preventDefault(); handleAddUnit(); }} 
                                        disabled={!newUnitName || newUnitName.trim() === "" || createUnitMutation.isPending === true} 
                                        className="btn btn-secondary text-sm h-9 px-3"
                                    >
                                        Add
                                    </button>
                                </td>
                            </tr>
                        )}
                    </tbody>
                </table>
            </div>
          </div>
        )}
        
        {/* TAB: QUICKBOOKS SETTINGS */}
        {activeTab === "quickbooks" && (
          <div className="bg-paper border border-line rounded-2xl shadow-sm p-6 md:p-8 animate-fade-in">
            <h4 className="text-[16px] font-semibold text-ink mb-6 pb-4 border-b border-line/50">Quickbooks Settings</h4>
            
            <div className="bg-cyan-50 text-cyan-800 border border-cyan-200 rounded-xl p-4 text-[13.5px] flex gap-3 shadow-sm items-start mb-6">
                <LinkIcon className="w-5 h-5 shrink-0 text-cyan-600 mt-0.5" />
                <span className="font-medium">It is only One-Way Sync. If you create an invoice or payment here then an invoice or payment will be created on Quickbooks too.</span>
            </div>
            
            <div className="max-w-md">
                <ToggleSwitch 
                    label="Sync Status" 
                    checked={quickbooksSyncStatus} 
                    onChange={setQuickbooksSyncStatus} 
                    disabled={!isAdmin} 
                />
            </div>
          </div>
        )}
        
        {/* TAB: INVOICE PAYMENT DETAILS */}
        {activeTab === "payment" && (
          <div className="space-y-6">
            <PaymentQrSettings isAdmin={isAdmin} />
            <div className="bg-paper border border-line rounded-2xl shadow-sm p-6 md:p-8 animate-fade-in">
                <h4 className="text-[16px] font-semibold text-ink mb-6 pb-4 border-b border-line/50">Payment Gateways</h4>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-8">
                    {/* Razorpay */}
                    <div className="space-y-4">
                        <h5 className="font-medium text-ink flex items-center gap-2"><Wallet className="w-4 h-4" /> Razorpay</h5>
                        <div className="space-y-3">
                            <div>
                                <label className="text-[13px] font-medium text-muted block mb-1">Key ID</label>
                                <input type="text" value={razorpayKeyId} onChange={e => setRazorpayKeyId(e.target.value)} disabled={!isAdmin} className="input w-full bg-bone/30 focus:bg-white" placeholder="rzp_test_..." />
                            </div>
                            <div>
                                <label className="text-[13px] font-medium text-muted block mb-1">Key Secret</label>
                                <input type="password" value={razorpayKeySecret} onChange={e => setRazorpayKeySecret(e.target.value)} disabled={!isAdmin} className="input w-full bg-bone/30 focus:bg-white" placeholder="Secret Key" />
                            </div>
                        </div>
                    </div>

                    {/* Stripe */}
                    <div className="space-y-4">
                        <h5 className="font-medium text-ink flex items-center gap-2"><DollarSign className="w-4 h-4" /> Stripe</h5>
                        <div className="space-y-3">
                            <div>
                                <label className="text-[13px] font-medium text-muted block mb-1">Public Key</label>
                                <input type="text" value={stripePublicKey} onChange={e => setStripePublicKey(e.target.value)} disabled={!isAdmin} className="input w-full bg-bone/30 focus:bg-white" placeholder="pk_test_..." />
                            </div>
                            <div>
                                <label className="text-[13px] font-medium text-muted block mb-1">Secret Key</label>
                                <input type="password" value={stripeSecretKey} onChange={e => setStripeSecretKey(e.target.value)} disabled={!isAdmin} className="input w-full bg-bone/30 focus:bg-white" placeholder="sk_test_..." />
                            </div>
                        </div>
                    </div>

                    {/* PayPal */}
                    <div className="space-y-4 md:col-span-2 max-w-md">
                        <h5 className="font-medium text-ink flex items-center gap-2"><Wallet className="w-4 h-4" /> PayPal</h5>
                        <div className="space-y-3">
                            <div>
                                <label className="text-[13px] font-medium text-muted block mb-1">Client ID</label>
                                <input type="text" value={paypalClientId} onChange={e => setPaypalClientId(e.target.value)} disabled={!isAdmin} className="input w-full bg-bone/30 focus:bg-white" placeholder="Client ID" />
                            </div>
                            <div>
                                <label className="text-[13px] font-medium text-muted block mb-1">Secret</label>
                                <input type="password" value={paypalSecret} onChange={e => setPaypalSecret(e.target.value)} disabled={!isAdmin} className="input w-full bg-bone/30 focus:bg-white" placeholder="Secret" />
                            </div>
                        </div>
                    </div>
                </div>
            </div>

            <PaymentDetailsTab isAdmin={isAdmin} paymentMethods={paymentMethods || []} isLoading={paymentMethodsLoading} setDeleteConfirm={setDeleteConfirm} />
          </div>
        )}

            {deleteConfirm.isOpen && (
                <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/40 backdrop-blur-sm animate-in fade-in duration-200">
                    <div className="bg-paper w-full max-w-md rounded-3xl shadow-2xl overflow-hidden border border-line animate-in zoom-in-95 duration-200 m-4">
                        <div className="p-6 md:p-8 flex flex-col items-center text-center">
                            <div className="w-16 h-16 bg-rose-50 rounded-full flex items-center justify-center mb-6">
                                <AlertTriangle className="w-8 h-8 text-rose-500" />
                            </div>
                            <h3 className="text-xl font-bold text-ink mb-3">{deleteConfirm.title}</h3>
                            <p className="text-[15px] text-muted leading-relaxed mb-8">
                                {deleteConfirm.message}
                            </p>
                            
                            <div className="flex items-center gap-3 w-full">
                                <button 
                                    onClick={() => setDeleteConfirm(prev => ({ ...prev, isOpen: false }))} 
                                    className="flex-1 btn bg-bone hover:bg-bone/80 text-ink px-6 py-3 rounded-2xl text-[14px] font-semibold transition-colors"
                                >
                                    Cancel
                                </button>
                                <button 
                                    onClick={() => {
                                        if (deleteConfirm.id) {
                                            if (deleteConfirm.type === 'unit') {
                                                deleteUnitMutation.mutate(deleteConfirm.id, {
                                                    onSettled: () => setDeleteConfirm(prev => ({ ...prev, isOpen: false }))
                                                });
                                            } else if (deleteConfirm.type === 'payment_method') {
                                                deletePaymentMethodMutation.mutate(deleteConfirm.id, {
                                                    onSettled: () => setDeleteConfirm(prev => ({ ...prev, isOpen: false }))
                                                });
                                            }
                                        }
                                    }}
                                    disabled={deleteUnitMutation.isPending || deletePaymentMethodMutation.isPending}
                                    className="flex-1 btn bg-rose-500 hover:bg-rose-600 text-white px-6 py-3 rounded-2xl text-[14px] font-semibold flex items-center justify-center gap-2 shadow-sm transition-all disabled:opacity-50"
                                >
                                    {(deleteUnitMutation.isPending || deletePaymentMethodMutation.isPending) ? (
                                        <Loader2 className="w-4 h-4 animate-spin" />
                                    ) : (
                                        <Trash2 className="w-4 h-4" />
                                    )}
                                    Delete
                                </button>
                            </div>
                        </div>
                    </div>
                </div>
            )}

      </div>
    </div>
  );
}

// Payment Details Tab Subcomponent
function PaymentDetailsTab({ isAdmin, paymentMethods, isLoading, setDeleteConfirm }: { isAdmin: boolean, paymentMethods: any[], isLoading: boolean, setDeleteConfirm: any }) {
    const [isModalOpen, setIsModalOpen] = useState(false);
    const [editingMethod, setEditingMethod] = useState<any | null>(null);
    const createMutation = useCreatePaymentMethod();
    const updateMutation = useUpdatePaymentMethod();
    const deleteMutation = useDeletePaymentMethod();
    
    const [title, setTitle] = useState("");
    const [details, setDetails] = useState("");
    const [qrCode, setQrCode] = useState("");

    const openModal = (method: any | null = null) => {
        setEditingMethod(method);
        setTitle(method ? method.title : "");
        setDetails(method ? method.details : "");
        setQrCode(method ? (method.qr_code || "") : "");
        setIsModalOpen(true);
    };

    const handleSave = () => {
        if (!title.trim()) return;
        
        const payload = { title, details, qr_code: qrCode };
        
        if (editingMethod) {
            updateMutation.mutate({ id: editingMethod.id, data: payload }, {
                onSuccess: () => setIsModalOpen(false)
            });
        } else {
            createMutation.mutate(payload, {
                onSuccess: () => setIsModalOpen(false)
            });
        }
    };
    
    const handleDelete = (id: number) => {
        setDeleteConfirm({
            isOpen: true,
            type: 'payment_method',
            id: id,
            title: 'Delete Payment Method',
            message: 'Are you sure you want to delete this payment method? This action cannot be undone.'
        });
    };

    return (
        <div className="bg-paper border border-line rounded-2xl shadow-sm overflow-hidden animate-fade-in">
            <div className="p-6 md:p-8 flex items-center justify-between border-b border-line/50">
              <h4 className="text-[16px] font-semibold text-ink">Invoice Payment Details</h4>
              {isAdmin && (
                <button 
                  onClick={() => openModal()}
                  className="btn btn-primary text-[13px] px-4 py-2 bg-ink hover:bg-ink/80 text-white rounded-lg flex items-center gap-2 transition-colors">
                    <Plus className="w-4 h-4" /> Add Payment Detail
                </button>
              )}
            </div>
            
            {isLoading ? (
                <div className="p-12 flex justify-center text-muted"><Loader2 className="w-8 h-8 animate-spin" /></div>
            ) : !((paymentMethods as any)?.results || paymentMethods || []).length ? (
                <div className="p-12 text-center flex flex-col items-center justify-center animate-fade-in">
                    <div className="w-16 h-16 bg-bone rounded-full flex items-center justify-center mb-4">
                        <Wallet className="w-8 h-8 text-muted" />
                    </div>
                    <p className="text-[14px]">No payment details configured yet.</p>
                </div>
            ) : (
                <div className="overflow-x-auto">
                    <table className="w-full text-left text-[13.5px]">
                        <thead className="bg-bone/40 text-muted border-b border-line">
                            <tr>
                                <th className="px-6 py-4 font-medium">Title</th>
                                <th className="px-6 py-4 font-medium">Payment Details</th>
                                <th className="px-6 py-4 font-medium text-right">Action</th>
                            </tr>
                        </thead>
                        <tbody className="divide-y divide-line">
                            {((paymentMethods as any)?.results || paymentMethods || []).map((method: any) => (
                                <tr key={method.id} className="hover:bg-bone/20 transition-colors">
                                    <td className="px-6 py-4 font-medium text-ink w-1/4">{method.title}</td>
                                    <td className="px-6 py-4 text-muted max-w-md whitespace-pre-wrap">{method.details}</td>
                                    <td className="px-6 py-4 text-right w-32">
                                        {isAdmin && (
                                            <div className="flex items-center justify-end gap-2">
                                                <button onClick={() => openModal(method)} className="p-2 text-muted hover:text-ink bg-bone/30 hover:bg-ink/10 rounded-lg transition-colors"><Edit2 className="w-4 h-4" /></button>
                                                <button onClick={() => handleDelete(method.id)} className="p-2 text-muted hover:text-rose-600 bg-bone/30 hover:bg-rose-50 rounded-lg transition-colors"><Trash2 className="w-4 h-4" /></button>
                                            </div>
                                        )}
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            )}
            
            {/* Payment Modal */}
            {isModalOpen && (
                <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-ink/40 backdrop-blur-sm animate-fade-in">
                    <div className="bg-paper w-full max-w-xl rounded-2xl shadow-xl overflow-hidden animate-rise">
                        <div className="flex items-center justify-between p-5 border-b border-line">
                            <h3 className="font-semibold text-[16px] text-ink">{editingMethod ? "Edit Payment Detail" : "Add Payment Detail"}</h3>
                            <button onClick={() => setIsModalOpen(false)} className="p-1.5 text-muted hover:text-ink rounded-lg transition-colors"><XCircle className="w-5 h-5" /></button>
                        </div>
                        <div className="p-6 space-y-6">
                            <div className="space-y-1.5">
                                <label className="text-[13px] font-medium text-muted">Title <span className="text-rose-500">*</span></label>
                                <input 
                                    type="text" 
                                    value={title} 
                                    onChange={e => setTitle(e.target.value)} 
                                    placeholder="Payment Description (e.g. HDFC)"
                                    className="input w-full h-11 bg-white focus:bg-white focus:ring-2 focus:ring-ink/20 border-line" 
                                />
                            </div>
                            <div className="space-y-1.5">
                                <label className="text-[13px] font-medium text-muted">Payment Details</label>
                                <textarea 
                                    value={details} 
                                    onChange={e => setDetails(e.target.value)} 
                                    placeholder="Add Payment Method Details (e.g., Bank Account, Transfer Information)"
                                    className="input w-full p-3 min-h-[100px] bg-white focus:bg-white focus:ring-2 focus:ring-ink/20 border-line resize-none" 
                                />
                            </div>
                            <div className="space-y-1.5">
                                <label className="text-[13px] font-medium text-muted">QR Code URL</label>
                                <div className="border-2 border-dashed border-line rounded-xl p-6 flex flex-col items-center justify-center bg-bone/20 hover:bg-bone/40 transition-colors group text-center relative overflow-hidden">
                                    <input 
                                        type="url" 
                                        value={qrCode} 
                                        onChange={e => setQrCode(e.target.value)} 
                                        placeholder="Enter image URL for QR code..."
                                        className="w-full h-11 px-4 text-[13px] bg-white border border-line rounded-lg focus:outline-ink/50 z-10"
                                    />
                                    {qrCode && (
                                        <div className="mt-4 p-2 bg-white rounded-lg border border-line shadow-sm relative">
                                            <img src={qrCode} alt="QR Code Preview" className="w-24 h-24 object-contain" onError={(e) => (e.currentTarget.style.display = 'none')} />
                                        </div>
                                    )}
                                </div>
                            </div>
                        </div>
                        <div className="flex items-center justify-end gap-3 p-5 border-t border-line bg-bone/30">
                            <button onClick={() => setIsModalOpen(false)} className="btn text-[14px] px-5 py-2 hover:bg-bone/80 text-muted font-medium transition-colors">Close</button>
                            <button onClick={handleSave} disabled={!title.trim() || createMutation.isPending || updateMutation.isPending} className="btn bg-ink hover:bg-ink/80 text-white px-6 py-2 rounded-xl text-[14px] font-medium flex items-center gap-2 shadow-sm transition-all disabled:opacity-50">
                                {(createMutation.isPending || updateMutation.isPending) ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle className="w-4 h-4" />}
                                Save
                            </button>
                        </div>
                    </div>
                </div>
            )}

        </div>
    );
}

// Subcomponents
function ToggleSwitch({ label, checked, onChange, disabled }: { label: string, checked: boolean, onChange: (c: boolean) => void, disabled: boolean }) {
    return (
        <label className={cn("flex items-center justify-between cursor-pointer group bg-bone/30 hover:bg-bone/60 p-4 rounded-xl border border-transparent hover:border-line transition-all", disabled && "opacity-60 cursor-not-allowed")}>
            <span className="text-[14px] font-medium text-ink pr-4">{label}</span>
            <div className="relative">
                <input type="checkbox" checked={checked} onChange={e => !disabled && onChange(e.target.checked)} disabled={disabled} className="sr-only" />
                <div className={cn("block w-11 h-6 rounded-full transition-colors duration-300", checked ? "bg-emerald-500" : "bg-slate-300")} />
                <div className={cn("absolute left-1 top-1 bg-white w-4 h-4 rounded-full transition-transform duration-300 shadow-sm", checked ? "transform translate-x-5" : "")} />
            </div>
        </label>
    );
}

function PrefixRow({ title, prefix, setPrefix, separator, setSeparator, digits, setDigits, isAdmin, generatePreview }: any) {
    return (
        <div className="grid grid-cols-1 md:grid-cols-4 gap-6 bg-bone/20 p-5 rounded-2xl border border-line">
            <div className="space-y-1.5">
                <label className="text-[13px] font-medium text-muted">{title} Prefix <span className="text-rose-500">*</span></label>
                <input type="text" value={prefix} onChange={e => setPrefix(e.target.value)} disabled={!isAdmin} className="input w-full h-11 bg-white focus:bg-white focus:ring-2 focus:ring-ink/20 border-line" />
            </div>
            <div className="space-y-1.5">
                <label className="text-[13px] font-medium text-muted">Number Separator</label>
                <input type="text" value={separator} onChange={e => setSeparator(e.target.value)} disabled={!isAdmin} className="input w-full h-11 bg-white focus:bg-white focus:ring-2 focus:ring-ink/20 border-line" />
            </div>
            <div className="space-y-1.5">
                <label className="text-[13px] font-medium text-muted">Number Digits</label>
                <input type="number" min="1" max="10" value={digits} onChange={e => setDigits(Number(e.target.value))} disabled={!isAdmin} className="input w-full h-11 bg-white focus:bg-white focus:ring-2 focus:ring-ink/20 border-line" />
            </div>
            <div className="space-y-1.5">
                <label className="text-[13px] font-medium text-muted">Number Example</label>
                <div className="h-11 w-full bg-slate-100/80 text-ink/70 rounded-xl px-4 flex items-center font-mono text-[14px] border border-line/60">
                    {generatePreview(prefix, separator, digits)}
                </div>
            </div>
        </div>
    );
}
