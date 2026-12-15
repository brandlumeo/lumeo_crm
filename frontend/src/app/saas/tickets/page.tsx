"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  AlertCircle, Building2, CheckCircle2, Clock, LifeBuoy, Mail, MessageSquare, Search, Send, Trash2, User2,
} from "lucide-react";
import { relTime, saasApi, shortDate, type PlatformSupportTicket } from "@/lib/saas";
import {
  Badge, Button, Empty, Field, Kpi, Modal, PageHeader, Pagination, Panel, Segmented, Select, Skeleton, Table, Td, Th, inputCls,
} from "@/components/saas/ui";

const STATUS_STYLE: Record<string, string> = {
  open: "border-amber-400/25 bg-amber-400/10 text-amber-300",
  in_progress: "border-sky-400/25 bg-sky-400/10 text-sky-300",
  resolved: "border-emerald-400/25 bg-emerald-400/10 text-emerald-300",
  closed: "border-white/10 bg-white/[0.05] text-white/45",
};

const PRIORITY_STYLE: Record<string, string> = {
  low: "border-white/10 bg-white/[0.04] text-white/55",
  medium: "border-sky-400/20 bg-sky-400/10 text-sky-200",
  high: "border-amber-400/25 bg-amber-400/10 text-amber-300",
  urgent: "border-rose-400/30 bg-rose-500/15 text-rose-300",
};

export default function SaasSupportTicketsPage() {
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [status, setStatus] = useState<string>("");
  const [priority, setPriority] = useState<string>("");
  const [page, setPage] = useState(1);
  const [activeId, setActiveId] = useState<number | null>(null);
  const [replyText, setReplyText] = useState("");
  const [notesDraft, setNotesDraft] = useState("");

  useEffect(() => {
    const t = setTimeout(() => setQ(search), 250);
    return () => clearTimeout(t);
  }, [search]);
  useEffect(() => setPage(1), [q, status, priority]);

  const params = { search: q, status, priority, page, page_size: 25 };
  const { data, isLoading } = useQuery({
    queryKey: ["saas", "support-tickets", params],
    queryFn: () => saasApi.supportTickets(params),
    placeholderData: keepPreviousData,
  });

  const { data: detail, isLoading: loadingDetail } = useQuery({
    queryKey: ["saas", "support-ticket", activeId],
    queryFn: () => saasApi.supportTicket(activeId as number),
    enabled: activeId !== null,
  });

  useEffect(() => {
    if (detail) {
      setNotesDraft(detail.admin_notes || "");
    }
  }, [detail?.id, detail?.admin_notes]);

  const invalidate = () => {
    void qc.invalidateQueries({ queryKey: ["saas", "support-tickets"] });
    void qc.invalidateQueries({ queryKey: ["saas", "stats"] });
    if (activeId !== null) {
      void qc.invalidateQueries({ queryKey: ["saas", "support-ticket", activeId] });
    }
  };

  const updateMut = useMutation({
    mutationFn: ({ id, body }: { id: number; body: Record<string, unknown> }) => saasApi.updateSupportTicket(id, body),
    onSuccess: () => {
      toast.success("Support ticket updated");
      invalidate();
    },
    onError: (e: any) => toast.error(e?.response?.data?.detail || "Could not update ticket"),
  });

  const replyMut = useMutation({
    mutationFn: ({ id, body, nextStatus }: { id: number; body: string; nextStatus?: string }) =>
      saasApi.replySupportTicket(id, { body, ...(nextStatus ? { status: nextStatus } : {}) }),
    onSuccess: () => {
      toast.success("Reply sent to tenant");
      setReplyText("");
      invalidate();
    },
    onError: (e: any) => toast.error(e?.response?.data?.detail || "Failed to send reply"),
  });

  const deleteMut = useMutation({
    mutationFn: (id: number) => saasApi.deleteSupportTicket(id),
    onSuccess: () => {
      toast.success("Support ticket deleted");
      setActiveId(null);
      invalidate();
    },
    onError: (e: any) => toast.error(e?.response?.data?.detail || "Could not delete ticket"),
  });

  const counts = data?.counts || { all: 0, open: 0, in_progress: 0, resolved: 0, closed: 0 };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Customer Support"
        title="Platform Support Tickets"
        description="Support tickets, bug reports, and feature requests raised from Contact Support across every tenant company."
      />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Kpi label="Open" value={counts.open} hint="Awaiting response" icon={<AlertCircle className="h-4 w-4 text-amber-300" />} />
        <Kpi label="In Progress" value={counts.in_progress} hint="Currently being handled" icon={<Clock className="h-4 w-4 text-sky-300" />} />
        <Kpi label="Resolved" value={counts.resolved} hint="Completed requests" icon={<CheckCircle2 className="h-4 w-4 text-emerald-300" />} />
        <Kpi label="Total Raised" value={counts.all} hint="All companies combined" tone="gold" icon={<LifeBuoy className="h-4 w-4 text-[#D9B97A]" />} />
      </div>

      <Panel padded={false}>
        <div className="flex flex-col gap-3 border-b border-white/[0.06] p-4 lg:flex-row lg:items-center lg:p-5">
          <div className="relative w-full lg:max-w-xs">
            <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-white/30" />
            <input
              className={`${inputCls} pl-9`}
              placeholder="Search company, user, subject…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>

          <div className="overflow-x-auto">
            <Segmented
              value={status}
              onChange={setStatus}
              options={[
                { value: "", label: "All", count: counts.all },
                { value: "open", label: "Open", count: counts.open },
                { value: "in_progress", label: "In Progress", count: counts.in_progress },
                { value: "resolved", label: "Resolved", count: counts.resolved },
              ]}
            />
          </div>

          <div className="lg:ml-auto">
            <Select value={priority} onChange={setPriority} aria-label="Filter by priority">
              <option value="">All priorities</option>
              <option value="urgent">Urgent</option>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
            </Select>
          </div>
        </div>

        {isLoading ? (
          <div className="space-y-2 p-5">{[...Array(6)].map((_, i) => <Skeleton key={i} className="h-12" />)}</div>
        ) : !data || data.results.length === 0 ? (
          <Empty
            icon={<LifeBuoy className="h-5 w-5" />}
            title="No support tickets found"
            hint="Requests raised by any company via Contact Support appear here automatically."
          />
        ) : (
          <>
            <Table>
              <thead>
                <tr>
                  <Th>Ticket</Th>
                  <Th>Company</Th>
                  <Th>Raised By</Th>
                  <Th>Status</Th>
                  <Th>Priority</Th>
                  <Th>Replies</Th>
                  <Th className="text-right">Created</Th>
                </tr>
              </thead>
              <tbody>
                {data.results.map((t: PlatformSupportTicket) => (
                  <tr
                    key={t.id}
                    onClick={() => setActiveId(t.id)}
                    className="cursor-pointer transition hover:bg-white/[0.03]"
                  >
                    <Td className="whitespace-normal">
                      <div className="flex items-start gap-2.5 max-w-[360px]">
                        <span className="mt-0.5 font-mono text-[11.5px] text-[#D9B97A]">#{t.id}</span>
                        <div className="min-w-0">
                          <div className="font-medium text-white line-clamp-1">{t.subject}</div>
                          <div className="mt-0.5 text-[11.5px] text-white/40 line-clamp-1">{t.message}</div>
                        </div>
                      </div>
                    </Td>
                    <Td>
                      {t.company ? (
                        <Link
                          href={`/saas/companies/${t.company.id}`}
                          onClick={(e) => e.stopPropagation()}
                          className="inline-flex items-center gap-1.5 text-white/85 hover:text-[#E9D3A3]"
                        >
                          <Building2 className="h-3.5 w-3.5 text-white/35" />
                          <span className="truncate max-w-[180px]">{t.company.name}</span>
                        </Link>
                      ) : (
                        <span className="text-white/35">—</span>
                      )}
                    </Td>
                    <Td>
                      <div className="text-[12.5px] text-white/85">{t.submitted_by?.name}</div>
                      {t.submitted_by?.email && (
                        <div className="text-[11px] text-white/40">{t.submitted_by.email}</div>
                      )}
                    </Td>
                    <Td>
                      <Badge className={STATUS_STYLE[t.status] || STATUS_STYLE.open}>
                        {t.status.replace("_", " ")}
                      </Badge>
                    </Td>
                    <Td>
                      <Badge className={PRIORITY_STYLE[t.priority] || PRIORITY_STYLE.medium}>
                        {t.priority}
                      </Badge>
                    </Td>
                    <Td>
                      <span className="inline-flex items-center gap-1 text-[12px] text-white/55 tabular-nums">
                        <MessageSquare className="h-3.5 w-3.5 text-white/35" />
                        {t.reply_count}
                      </span>
                    </Td>
                    <Td className="text-right">
                      <span className="text-[12px] text-white/45" title={shortDate(t.created_at)}>
                        {relTime(t.created_at)}
                      </span>
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
            <Pagination page={data.page} pageSize={data.page_size} count={data.count} onPage={setPage} />
          </>
        )}
      </Panel>

      <Modal
        open={activeId !== null}
        onOpenChange={(open) => {
          if (!open) {
            setActiveId(null);
            setReplyText("");
          }
        }}
        wide
        title={detail ? `Ticket #${detail.id} — ${detail.subject}` : "Support Ticket"}
        description={
          detail ? (
            <span className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px]">
              {detail.company && (
                <Link href={`/saas/companies/${detail.company.id}`} className="inline-flex items-center gap-1 text-[#E9D3A3] hover:underline">
                  <Building2 className="h-3.5 w-3.5" />
                  {detail.company.name}
                </Link>
              )}
              <span className="inline-flex items-center gap-1">
                <User2 className="h-3.5 w-3.5" />
                {detail.submitted_by?.name}
              </span>
              {detail.submitted_by?.email && (
                <span className="inline-flex items-center gap-1">
                  <Mail className="h-3.5 w-3.5" />
                  {detail.submitted_by.email}
                </span>
              )}
              <span>· {shortDate(detail.created_at)}</span>
            </span>
          ) : undefined
        }
        footer={
          detail ? (
            <div className="flex w-full items-center justify-between gap-2">
              <Button
                variant="danger"
                size="sm"
                loading={deleteMut.isPending}
                onClick={() => {
                  if (confirm(`Delete support ticket #${detail.id}?`)) {
                    deleteMut.mutate(detail.id);
                  }
                }}
              >
                <Trash2 className="h-3.5 w-3.5" />
                Delete
              </Button>
              <Button variant="secondary" size="sm" onClick={() => setActiveId(null)}>
                Close
              </Button>
            </div>
          ) : undefined
        }
      >
        {loadingDetail || !detail ? (
          <div className="space-y-3">
            <Skeleton className="h-24" />
            <Skeleton className="h-16" />
          </div>
        ) : (
          <div className="space-y-5">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Field label="Status">
                <Select
                  className="w-full"
                  value={detail.status}
                  onChange={(val) => updateMut.mutate({ id: detail.id, body: { status: val } })}
                >
                  <option value="open">Open</option>
                  <option value="in_progress">In Progress</option>
                  <option value="resolved">Resolved</option>
                  <option value="closed">Closed</option>
                </Select>
              </Field>
              <Field label="Priority">
                <Select
                  className="w-full"
                  value={detail.priority}
                  onChange={(val) => updateMut.mutate({ id: detail.id, body: { priority: val } })}
                >
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                  <option value="urgent">Urgent</option>
                </Select>
              </Field>
            </div>

            <div className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-4">
              <div className="mb-1.5 text-[10.5px] font-medium uppercase tracking-[0.16em] text-white/35">
                Original Message
              </div>
              <p className="whitespace-pre-wrap text-[13.5px] leading-relaxed text-white/90">{detail.message}</p>
            </div>

            <div className="space-y-2.5">
              <div className="text-[10.5px] font-medium uppercase tracking-[0.16em] text-white/35">
                Conversation ({detail.replies?.length || 0})
              </div>
              {detail.replies && detail.replies.length > 0 ? (
                <div className="space-y-2.5 max-h-60 overflow-y-auto pr-1">
                  {detail.replies.map((r) => (
                    <div
                      key={r.id}
                      className={`rounded-xl border p-3.5 text-[13px] ${
                        r.is_admin_reply
                          ? "border-[#D9B97A]/25 bg-[#D9B97A]/[0.06]"
                          : "border-white/[0.07] bg-white/[0.02]"
                      }`}
                    >
                      <div className="mb-1 flex items-center justify-between gap-2 text-[11.5px]">
                        <span className="font-medium text-white/85">
                          {r.author_name}{" "}
                          {r.is_admin_reply && (
                            <span className="ml-1 rounded bg-[#D9B97A]/20 px-1.5 py-0.5 text-[10px] text-[#E9D3A3]">
                              Platform Support
                            </span>
                          )}
                        </span>
                        <span className="text-white/35">{relTime(r.created_at)}</span>
                      </div>
                      <p className="whitespace-pre-wrap text-white/80">{r.body}</p>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="rounded-xl border border-dashed border-white/10 p-3 text-center text-[12px] text-white/35">
                  No replies yet. Send a response below to notify the customer via email & in-app alert.
                </div>
              )}
            </div>

            <div className="space-y-2.5 border-t border-white/[0.06] pt-4">
              <Field label="Reply to Tenant">
                <textarea
                  rows={3}
                  value={replyText}
                  onChange={(e) => setReplyText(e.target.value)}
                  placeholder="Write a helpful response (emails the user & updates ticket thread)…"
                  className="w-full rounded-xl border border-white/10 bg-white/[0.03] p-3 text-[13px] text-white placeholder:text-white/30 outline-none transition focus:border-[#D9B97A]/50"
                />
              </Field>
              <div className="flex flex-wrap justify-end gap-2">
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={!replyText.trim()}
                  loading={replyMut.isPending}
                  onClick={() => replyMut.mutate({ id: detail.id, body: replyText.trim() })}
                >
                  <Send className="h-3.5 w-3.5" />
                  Send Reply
                </Button>
                <Button
                  variant="gold"
                  size="sm"
                  disabled={!replyText.trim()}
                  loading={replyMut.isPending}
                  onClick={() => replyMut.mutate({ id: detail.id, body: replyText.trim(), nextStatus: "resolved" })}
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Reply & Resolve
                </Button>
              </div>
            </div>

            <div className="space-y-2 border-t border-white/[0.06] pt-4">
              <Field label="Internal Admin Notes (only visible in SaaS Admin)">
                <textarea
                  rows={2}
                  value={notesDraft}
                  onChange={(e) => setNotesDraft(e.target.value)}
                  placeholder="Internal notes for your platform team…"
                  className="w-full rounded-xl border border-white/10 bg-white/[0.03] p-3 text-[12.5px] text-white placeholder:text-white/30 outline-none transition focus:border-[#D9B97A]/50"
                />
              </Field>
              <div className="flex justify-end">
                <Button
                  variant="secondary"
                  size="sm"
                  loading={updateMut.isPending}
                  disabled={notesDraft === (detail.admin_notes || "")}
                  onClick={() => updateMut.mutate({ id: detail.id, body: { admin_notes: notesDraft } })}
                >
                  Save Notes
                </Button>
              </div>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}

