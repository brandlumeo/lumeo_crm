"use client";

import { useState } from "react";
import * as Popover from "@radix-ui/react-popover";
import { ChevronRight, Check, Loader2, Settings } from "lucide-react";
import Link from "next/link";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { getInitials } from "@/lib/utils";
import { switchWorkspace } from "@/lib/api";
import type { WorkspaceOption } from "@/lib/types";

interface WorkspaceSwitcherProps {
  workspaceName: string;
  workspaceState: string;
  currentCompanyId?: string;
  workspaces?: WorkspaceOption[];
}

export function WorkspaceSwitcher({
  workspaceName,
  workspaceState,
  currentCompanyId,
  workspaces,
}: WorkspaceSwitcherProps) {
  const [open, setOpen] = useState(false);
  const [switchingId, setSwitchingId] = useState<string | null>(null);
  const queryClient = useQueryClient();

  const items: WorkspaceOption[] =
    workspaces && workspaces.length > 0
      ? workspaces
      : [
          {
            id: currentCompanyId || "current",
            name: workspaceName,
            slug: "",
            status: workspaceState,
            role: "",
            is_primary: true,
          },
        ];

  const handleSelectWorkspace = async (ws: WorkspaceOption) => {
    const isCurrent = ws.id === currentCompanyId || (!currentCompanyId && ws.is_primary);
    if (isCurrent || switchingId) {
      setOpen(false);
      return;
    }
    setSwitchingId(ws.id);
    try {
      const updatedUser = await switchWorkspace(ws.id);
      const rawImp = localStorage.getItem("lumeo_impersonation");
      if (rawImp && updatedUser?.company) {
        try {
          const parsed = JSON.parse(rawImp);
          parsed.company = { id: updatedUser.company.id, name: updatedUser.company.name };
          localStorage.setItem("lumeo_impersonation", JSON.stringify(parsed));
        } catch {
          // ignore malformed banner metadata
        }
      }
      queryClient.clear();
      setOpen(false);
      toast.success(`Switched to ${ws.name}`);
      window.location.href = "/dashboard";
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || "Could not switch workspace.");
      setSwitchingId(null);
    }
  };

  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger asChild>
        <button
          type="button"
          className="bg-bone-2 border border-line rounded-md px-3 py-2.5 flex items-center gap-2.5 text-left hover:border-ink-2/30 transition-colors"
        >
          <div className="w-7 h-7 rounded-md grid place-items-center text-white font-semibold text-xs bg-gradient-to-br from-accent to-gold shrink-0">
            {getInitials(workspaceName).slice(0, 1)}
          </div>
          <div className="flex-1 min-w-0">
            <div className="text-[13px] font-medium truncate text-ink">{workspaceName}</div>
            <div className="text-[11px] text-muted capitalize truncate">
              {items.length > 1 ? `${workspaceState} · ${items.length} workspaces` : workspaceState}
            </div>
          </div>
          <ChevronRight className={`w-3.5 h-3.5 text-muted transition-transform duration-200 ${open ? "rotate-90" : ""}`} />
        </button>
      </Popover.Trigger>

      <Popover.Portal>
        <Popover.Content
          align="start"
          sideOffset={8}
          className="z-[120] w-64 rounded-xl border border-line bg-paper p-1.5 shadow-xl animate-rise text-ink"
        >
          <div className="px-2 py-2 text-[10px] uppercase tracking-[0.12em] text-muted font-medium flex items-center justify-between">
            <span>Your Workspaces</span>
            {items.length > 1 && <span>{items.length}</span>}
          </div>

          <div className="flex flex-col gap-1 mb-2 max-h-64 overflow-y-auto">
            {items.map((ws) => {
              const isCurrent = ws.id === currentCompanyId || (!currentCompanyId && ws.is_primary);
              const isBusy = switchingId === ws.id;
              const subtext = isCurrent
                ? "Current"
                : [ws.role, ws.status?.replaceAll("_", " ")].filter(Boolean).join(" · ") || "Workspace";

              return (
                <button
                  key={ws.id}
                  type="button"
                  disabled={Boolean(switchingId)}
                  onClick={() => handleSelectWorkspace(ws)}
                  className={`flex items-center gap-2.5 rounded-lg px-2 py-2 text-left transition-colors w-full ${
                    isCurrent ? "bg-bone-2" : "hover:bg-bone-2/70"
                  }`}
                >
                  <div className="w-7 h-7 rounded-md grid place-items-center text-white font-semibold text-xs bg-gradient-to-br from-accent to-gold shrink-0">
                    {getInitials(ws.name).slice(0, 1)}
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="text-[13px] font-medium truncate text-ink">{ws.name}</div>
                    <div className="text-[11px] text-muted capitalize truncate">{subtext}</div>
                  </div>
                  {isBusy ? (
                    <Loader2 className="w-4 h-4 text-accent animate-spin shrink-0" />
                  ) : isCurrent ? (
                    <Check className="w-4 h-4 text-accent shrink-0" />
                  ) : null}
                </button>
              );
            })}
          </div>

          <div className="h-px bg-line my-1" />

          <div className="flex flex-col gap-0.5">
            <Link
              href="/settings"
              onClick={() => setOpen(false)}
              className="flex items-center gap-2 rounded-lg px-2 py-2 text-[13px] text-ink-2 hover:bg-bone-2 hover:text-ink transition-colors text-left w-full"
            >
              <div className="w-7 h-7 grid place-items-center rounded-md bg-bone text-muted shrink-0">
                <Settings className="w-4 h-4" />
              </div>
              <span className="font-medium">Workspace settings</span>
            </Link>
          </div>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}
