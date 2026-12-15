"use client";

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { X, CheckCircle2, Send, Building2, User2, Mail, MessageSquare, Clock } from "lucide-react";
import { useCurrentUser, useCurrentCompany } from "@/lib/queries";
import { fetchMySupportTickets, replyMySupportTicket, sendContactSupport, type MySupportTicket } from "@/lib/api";

export function SupportModal({ open, setOpen }: { open: boolean; setOpen: (v: boolean) => void }) {
  const qc = useQueryClient();
  const { data: user } = useCurrentUser();
  const { data: company } = useCurrentCompany();

  const [tab, setTab] = useState<"new" | "history">("new");
  const [subject, setSubject] = useState("General Inquiry");
  const [priority, setPriority] = useState("medium");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);
  const [successId, setSuccessId] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [replyDrafts, setReplyDrafts] = useState<Record<number, string>>({});
  const [replyingId, setReplyingId] = useState<number | null>(null);

  const { data: myTickets = [], isLoading: loadingHistory } = useQuery({
    queryKey: ["my-support-tickets"],
    queryFn: fetchMySupportTickets,
    enabled: open && tab === "history",
  });

  if (!open) return null;

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!message.trim()) {
      setError("Please enter a message.");
      return;
    }

    setLoading(true);
    setError("");

    try {
      const res = await sendContactSupport({ subject, message, priority });
      setSuccessId(res.ticket_id ?? 0);
      void qc.invalidateQueries({ queryKey: ["my-support-tickets"] });
    } catch (err: any) {
      setError(err?.response?.data?.detail || err.message || "Failed to send support message. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  async function handleReply(ticketId: number) {
    const body = (replyDrafts[ticketId] || "").trim();
    if (!body) return;
    setReplyingId(ticketId);
    try {
      await replyMySupportTicket(ticketId, body);
      setReplyDrafts((prev) => ({ ...prev, [ticketId]: "" }));
      void qc.invalidateQueries({ queryKey: ["my-support-tickets"] });
    } catch {
      // keep draft intact if request fails
    } finally {
      setReplyingId(null);
    }
  }

  function handleClose() {
    setOpen(false);
    setTimeout(() => {
      setSuccessId(null);
      setMessage("");
      setError("");
      setTab("new");
    }, 200);
  }

  return (
    <div className="fixed inset-0 z-[200] bg-black/50 backdrop-blur-sm flex items-center justify-center p-4 animate-in fade-in duration-200">
      <div className="bg-paper border border-line rounded-xl shadow-2xl w-full max-w-lg max-h-[90vh] flex flex-col overflow-hidden animate-in zoom-in-95 duration-200">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-line bg-bone shrink-0">
          <div>
            <h3 className="font-serif text-lg text-ink">Contact Lumeo Support</h3>
            <p className="text-xs text-muted mt-0.5">We are here to help your workspace succeed</p>
          </div>
          <button
            onClick={handleClose}
            className="text-muted hover:text-ink transition-colors p-1 rounded-lg hover:bg-bone-2"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Mode Switcher */}
        <div className="flex border-b border-line bg-bone/50 px-6 gap-6 shrink-0">
          <button
            type="button"
            onClick={() => {
              setTab("new");
              setSuccessId(null);
            }}
            className={`py-2.5 text-xs font-semibold border-b-2 transition-colors ${
              tab === "new" ? "border-ink text-ink" : "border-transparent text-muted hover:text-ink"
            }`}
          >
            Raise Ticket
          </button>
          <button
            type="button"
            onClick={() => setTab("history")}
            className={`py-2.5 text-xs font-semibold border-b-2 transition-colors ${
              tab === "history" ? "border-ink text-ink" : "border-transparent text-muted hover:text-ink"
            }`}
          >
            My Requests
          </button>
        </div>

        <div className="overflow-y-auto flex-1">
          {tab === "history" ? (
            <div className="p-6 space-y-4">
              {loadingHistory ? (
                <p className="text-xs text-muted text-center py-8">Loading your support requests...</p>
              ) : myTickets.length === 0 ? (
                <div className="text-center py-8 text-xs text-muted">
                  You haven&apos;t raised any support tickets yet.
                </div>
              ) : (
                myTickets.map((t: MySupportTicket) => (
                  <div key={t.id} className="rounded-lg border border-line bg-bone/30 p-4 space-y-3">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <span className="font-mono text-[10px] text-muted">TICKET #{t.id}</span>
                        <h4 className="text-sm font-semibold text-ink">{t.subject}</h4>
                      </div>
                      <span className="text-[10px] uppercase tracking-wider px-2 py-0.5 rounded-full border border-line bg-paper text-ink font-medium shrink-0">
                        {t.status.replace("_", " ")}
                      </span>
                    </div>
                    <p className="text-xs text-ink/80 whitespace-pre-wrap">{t.message}</p>
                    <div className="flex items-center gap-2 text-[11px] text-muted">
                      <Clock className="w-3 h-3" />
                      <span>{new Date(t.created_at).toLocaleString()}</span>
                    </div>

                    {t.replies?.length > 0 && (
                      <div className="space-y-2 border-t border-line pt-2.5">
                        {t.replies.map((r) => (
                          <div
                            key={r.id}
                            className={`rounded-md p-2.5 text-xs ${
                              r.is_admin_reply ? "bg-emerald-500/10 border border-emerald-500/20" : "bg-paper border border-line"
                            }`}
                          >
                            <div className="font-semibold text-ink mb-0.5">
                              {r.is_admin_reply ? "Lumeo Support" : r.author_name}
                            </div>
                            <p className="text-ink/85 whitespace-pre-wrap">{r.body}</p>
                          </div>
                        ))}
                      </div>
                    )}

                    <div className="flex gap-2 pt-1">
                      <input
                        type="text"
                        value={replyDrafts[t.id] || ""}
                        onChange={(e) => setReplyDrafts((prev) => ({ ...prev, [t.id]: e.target.value }))}
                        placeholder="Add a follow-up note..."
                        className="flex-1 bg-paper border border-line rounded-md px-2.5 py-1.5 text-xs text-ink outline-none focus:border-ink"
                      />
                      <button
                        type="button"
                        disabled={replyingId === t.id || !(replyDrafts[t.id] || "").trim()}
                        onClick={() => handleReply(t.id)}
                        className="bg-ink text-paper px-3 py-1.5 rounded-md text-xs font-medium disabled:opacity-50"
                      >
                        {replyingId === t.id ? "..." : "Reply"}
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>
          ) : successId !== null ? (
            <div className="p-8 text-center">
              <div className="w-12 h-12 bg-emerald-500/10 text-emerald-500 rounded-full flex items-center justify-center mx-auto mb-4 border border-emerald-500/20">
                <CheckCircle2 className="w-6 h-6" />
              </div>
              <h4 className="font-serif text-xl text-ink mb-2">
                {successId ? `Ticket #${successId} Submitted!` : "Message Sent Successfully!"}
              </h4>
              <p className="text-sm text-muted max-w-sm mx-auto mb-6">
                Our platform support team has received your request along with your workspace details. You can track replies anytime under My Requests.
              </p>
              <div className="flex items-center justify-center gap-3">
                <button
                  type="button"
                  onClick={() => {
                    setSuccessId(null);
                    setMessage("");
                    setTab("history");
                  }}
                  className="border border-line text-ink px-4 py-2 rounded-md text-xs font-medium hover:bg-bone-2 inline-flex items-center gap-1.5"
                >
                  <MessageSquare className="w-3.5 h-3.5" />
                  View My Requests
                </button>
                <button
                  type="button"
                  onClick={handleClose}
                  className="bg-ink text-paper px-6 py-2 rounded-md text-xs font-medium hover:opacity-90 transition-opacity"
                >
                  Done
                </button>
              </div>
            </div>
          ) : (
            <form onSubmit={handleSubmit} className="p-6 space-y-4">
              {/* Verified sender info */}
              <div className="bg-bone-2 border border-line rounded-lg p-3 space-y-2 text-xs">
                <div className="text-[10px] uppercase tracking-wider text-muted font-mono font-bold">
                  Verified Sender Identity
                </div>
                <div className="grid grid-cols-2 gap-2 text-muted">
                  <div className="flex items-center gap-2 truncate">
                    <Building2 className="w-3.5 h-3.5 text-ink shrink-0" />
                    <span className="truncate">Company: <strong className="text-ink">{company?.name || "Lumeo Workspace"}</strong></span>
                  </div>
                  <div className="flex items-center gap-2 truncate">
                    <User2 className="w-3.5 h-3.5 text-ink shrink-0" />
                    <span className="truncate">User: <strong className="text-ink">{user?.first_name || user?.username || "Admin"}</strong></span>
                  </div>
                  <div className="col-span-2 flex items-center gap-2 truncate">
                    <Mail className="w-3.5 h-3.5 text-ink shrink-0" />
                    <span className="truncate">Email: <strong className="text-ink">{user?.email || user?.username || "User Email"}</strong></span>
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div className="sm:col-span-2">
                  <label className="block text-xs font-medium text-ink mb-1.5">Select Subject</label>
                  <select
                    value={subject}
                    onChange={(e) => setSubject(e.target.value)}
                    className="w-full bg-paper border border-line rounded-md px-3 py-2 text-sm text-ink outline-none focus:border-ink transition-colors"
                  >
                    <option value="General Inquiry">General Inquiry</option>
                    <option value="Billing & Subscriptions">Billing & Subscriptions</option>
                    <option value="Feature Request">Feature Request</option>
                    <option value="Bug Report & Technical Issue">Bug Report & Technical Issue</option>
                    <option value="Account Management">Account Management</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-medium text-ink mb-1.5">Priority</label>
                  <select
                    value={priority}
                    onChange={(e) => setPriority(e.target.value)}
                    className="w-full bg-paper border border-line rounded-md px-3 py-2 text-sm text-ink outline-none focus:border-ink transition-colors"
                  >
                    <option value="low">Low</option>
                    <option value="medium">Medium</option>
                    <option value="high">High</option>
                    <option value="urgent">Urgent</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-ink mb-1.5">How can we help you?</label>
                <textarea
                  value={message}
                  onChange={(e) => setMessage(e.target.value)}
                  placeholder="Describe your question or issue in detail..."
                  rows={5}
                  className="w-full bg-paper border border-line rounded-md p-3 text-sm text-ink outline-none focus:border-ink transition-colors resize-none"
                  required
                />
              </div>

              {error && (
                <div className="text-xs text-red-500 bg-red-500/10 border border-red-500/20 p-2.5 rounded-md">
                  {error}
                </div>
              )}

              <div className="flex items-center justify-end gap-3 pt-2">
                <button
                  type="button"
                  onClick={handleClose}
                  className="px-4 py-2 text-xs font-medium text-muted hover:text-ink transition-colors"
                  disabled={loading}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={loading}
                  className="bg-ink text-paper px-5 py-2 rounded-md text-xs font-medium hover:opacity-90 transition-opacity flex items-center gap-2 disabled:opacity-50"
                >
                  {loading ? (
                    <span>Sending...</span>
                  ) : (
                    <>
                      <Send className="w-3.5 h-3.5" />
                      <span>Send Message</span>
                    </>
                  )}
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
