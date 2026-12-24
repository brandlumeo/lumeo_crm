"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ExternalLink, FileText, Loader2, Mail, Send, X } from "lucide-react";
import { useCurrentCompany, useCurrentUser, useEmailTemplates, useSendEmail } from "@/lib/queries";
import { EmailLetterpadFrame } from "@/components/email-letterpad-preview";

interface SendEmailModalProps {
  open: boolean;
  onClose: () => void;
  recipientName: string;
  recipientEmail?: string | null;
  customerId?: number;
  leadId?: number;
}

export function SendEmailModal({
  open,
  onClose,
  recipientName,
  recipientEmail,
  customerId,
  leadId,
}: SendEmailModalProps) {
  const queryClient = useQueryClient();
  const { data: company } = useCurrentCompany();
  const { data: user } = useCurrentUser();
  const { data: templates = [] } = useEmailTemplates();
  const sendMutation = useSendEmail();

  const [toEmail, setToEmail] = useState(recipientEmail || "");
  const [templateId, setTemplateId] = useState("");
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [useLetterhead, setUseLetterhead] = useState(true);

  useEffect(() => {
    if (!open) return;
    setToEmail(recipientEmail || "");
    setTemplateId("");
    setSubject("");
    setBody("");
    setUseLetterhead(Boolean(company?.email_letterhead_enabled ?? true));
  }, [open, recipientEmail, company?.email_letterhead_enabled]);

  if (!open) return null;

  const senderName =
    user?.first_name ? `${user.first_name} ${user.last_name || ""}`.trim() : user?.username || "Team Member";

  const applyTemplate = (id: string) => {
    setTemplateId(id);
    if (!id) return;
    const found = templates.find((t) => String(t.id) === id);
    if (found) {
      setSubject(found.subject);
      setBody(found.body_content);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!toEmail.trim() || !subject.trim() || !body.trim()) {
      toast.error("Recipient email, subject, and message are required.");
      return;
    }
    try {
      await sendMutation.mutateAsync({
        to_email: toEmail.trim(),
        subject: subject.trim(),
        body: body.trim(),
        customer_id: customerId,
        lead_id: leadId,
        use_letterhead: useLetterhead,
      });
      toast.success(`Email sent to ${toEmail.trim()}.`);
      void queryClient.invalidateQueries({ queryKey: ["crm", "activities"] });
      void queryClient.invalidateQueries({ queryKey: ["crm", "email-messages"] });
      onClose();
    } catch (err: any) {
      toast.error(err?.response?.data?.error || err?.response?.data?.detail || "Failed to send email.");
    }
  };

  return (
    <div
      className="fixed inset-0 z-[75] flex items-center justify-center p-2.5 sm:p-4 bg-black/50 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="bg-paper border border-line rounded-xl shadow-2xl w-full max-w-2xl max-h-[94dvh] sm:max-h-[90vh] flex flex-col overflow-hidden min-w-0"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="px-4 sm:px-6 py-3.5 border-b border-line bg-bone flex items-center justify-between gap-3 shrink-0">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-8 h-8 rounded-lg bg-ink text-paper flex items-center justify-center shrink-0">
              <Mail className="w-4 h-4" />
            </div>
            <div className="min-w-0">
              <h3 className="font-serif text-lg text-ink truncate">Email {recipientName}</h3>
              <p className="text-xs text-muted truncate">
                {useLetterhead ? "Company Letterpad preloaded automatically" : "Plain email without letterpad"}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-muted hover:text-ink hover:bg-bone-2 shrink-0"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="flex-1 min-h-0 overflow-y-auto p-4 sm:p-6 space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="label">To Email</label>
              <input
                type="email"
                required
                value={toEmail}
                onChange={(e) => setToEmail(e.target.value)}
                placeholder="customer@example.com"
                className="input text-sm"
              />
            </div>
            <div>
              <label className="label">Email Template (Optional)</label>
              <select
                value={templateId}
                onChange={(e) => applyTemplate(e.target.value)}
                className="input text-sm"
              >
                <option value="">-- Direct Compose --</option>
                {templates.map((t) => (
                  <option key={t.id} value={String(t.id)}>
                    {t.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label className="label">Subject</label>
            <input
              type="text"
              required
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              placeholder={`Message from ${company?.name || "our team"}`}
              className="input text-sm"
            />
          </div>

          {/* Letterpad toggle + Configure link */}
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-line bg-bone/50 px-3 py-2">
            <label className="inline-flex items-center gap-2 text-xs font-medium text-ink cursor-pointer">
              <input
                type="checkbox"
                checked={useLetterhead}
                onChange={(e) => setUseLetterhead(e.target.checked)}
                className="accent-[#1A1714]"
              />
              <FileText className="w-3.5 h-3.5 text-accent" />
              <span>Preload Company Letterpad</span>
            </label>
            <div className="flex items-center gap-3 text-xs">
              <Link
                href="/settings?tab=letterpad"
                onClick={onClose}
                className="text-accent hover:underline font-medium"
              >
                Customize Letterpad
              </Link>
              {toEmail && (
                <a
                  href={`mailto:${toEmail}`}
                  className="inline-flex items-center gap-1 text-muted hover:text-ink"
                >
                  Open in Mail App <ExternalLink className="w-3 h-3" />
                </a>
              )}
            </div>
          </div>

          {/* Compose inside live letterpad frame or plain box */}
          {useLetterhead ? (
            <EmailLetterpadFrame company={company} senderName={senderName} compact>
              <textarea
                rows={6}
                required
                value={body}
                onChange={(e) => setBody(e.target.value)}
                placeholder={`Dear ${recipientName || "Customer"},\n\nWrite your message here...`}
                className="w-full rounded-lg border border-[#E5DFD3] bg-[#FFFDF9] p-3 text-sm text-[#231F1B] outline-none focus:border-ink resize-y min-h-[140px]"
              />
            </EmailLetterpadFrame>
          ) : (
            <div>
              <label className="label">Message</label>
              <textarea
                rows={6}
                required
                value={body}
                onChange={(e) => setBody(e.target.value)}
                placeholder={`Dear ${recipientName || "Customer"},\n\nWrite your message here...`}
                className="input min-h-[150px] text-sm"
              />
            </div>
          )}

          <div className="flex flex-col-reverse sm:flex-row justify-end gap-2.5 pt-2 border-t border-line">
            <button type="button" onClick={onClose} className="btn btn-secondary w-full sm:w-auto justify-center">
              Cancel
            </button>
            <button
              type="submit"
              disabled={sendMutation.isPending}
              className="btn btn-primary w-full sm:w-auto justify-center inline-flex items-center gap-2"
            >
              {sendMutation.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
              {sendMutation.isPending ? "Sending..." : "Send Email"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
