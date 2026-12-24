"use client";

import React from "react";
import type { CompanyDetail } from "@/lib/types";
import { getMediaUrl } from "@/lib/utils";

interface EmailLetterpadFrameProps {
  company?: Partial<CompanyDetail> | null;
  mode?: "structured" | "banner";
  logoUrl?: string | null;
  accentColor?: string | null;
  tagline?: string | null;
  signature?: string | null;
  footer?: string | null;
  senderName?: string;
  children: React.ReactNode;
  compact?: boolean;
}

function renderInlineTags(text: string, companyName: string, senderName: string) {
  return text
    .replace(/\{\{\s*company_name\s*\}\}/g, companyName)
    .replace(/\{\s*company_name\s*\}/g, companyName)
    .replace(/\{\{\s*user_name\s*\}\}/g, senderName)
    .replace(/\{\s*user_name\s*\}/g, senderName);
}

export function formatCompanyAddress(company?: Partial<CompanyDetail> | null): string {
  if (!company) return "";
  return [
    company.address_line1,
    company.address_line2,
    company.city,
    company.state,
    company.postal_code,
    company.country,
  ]
    .filter((v): v is string => Boolean(v && v.trim()))
    .join(", ");
}

export function EmailLetterpadFrame({
  company,
  mode,
  logoUrl,
  accentColor,
  tagline,
  signature,
  footer,
  senderName = "Team Member",
  children,
  compact = false,
}: EmailLetterpadFrameProps) {
  const companyName = company?.name || "Your Company";
  const resolvedMode = mode ?? company?.email_letterhead_mode ?? "structured";
  const rawLogo =
    logoUrl !== undefined
      ? logoUrl
      : company?.effective_letterhead_logo || company?.email_letterhead_logo || company?.invoice_logo || "";
  const resolvedLogo = rawLogo ? getMediaUrl(rawLogo) : "";
  const accent = (accentColor ?? company?.email_letterhead_accent_color) || "#1A1714";
  const resolvedTagline = (tagline ?? company?.email_letterhead_tagline ?? "").trim();
  const rawSig = (signature ?? company?.email_letterhead_signature ?? "").trim();
  const resolvedSig = rawSig ? renderInlineTags(rawSig, companyName, senderName) : "";

  const rawFooter = (footer ?? company?.email_letterhead_footer ?? "").trim();
  const defaultFooter = [
    formatCompanyAddress(company),
    company?.company_email,
    company?.company_website,
  ]
    .filter(Boolean)
    .join(" · ");
  const resolvedFooter = rawFooter || defaultFooter || companyName;

  return (
    <div className={compact ? "rounded-xl bg-[#F5F2EB] p-2.5 border border-[#E5DFD3]" : "rounded-xl bg-[#F5F2EB] p-4 sm:p-5 border border-[#E5DFD3]"}>
      <div className="bg-white border border-[#E5DFD3] rounded-lg overflow-hidden shadow-xs text-[#231F1B]">
        {/* Header */}
        {resolvedMode === "banner" && resolvedLogo ? (
          <div style={{ borderBottom: `3px solid ${accent}` }} className="bg-white">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={resolvedLogo}
              alt={`${companyName} Letterpad`}
              className="w-full h-auto max-h-36 object-contain bg-white block"
            />
          </div>
        ) : (
          <div
            style={{ borderTop: `4px solid ${accent}` }}
            className="bg-[#FFFDF9] px-5 py-4 border-b border-[#EAE4D8] flex flex-wrap items-center justify-between gap-3"
          >
            <div className="flex items-center gap-3 min-w-0">
              {resolvedLogo && (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={resolvedLogo}
                  alt={companyName}
                  className="max-h-11 max-w-[130px] w-auto object-contain shrink-0"
                />
              )}
              <div className="min-w-0">
                <div className="font-serif text-[17px] font-bold text-[#1A1714] leading-tight truncate">
                  {companyName}
                </div>
                {resolvedTagline && (
                  <div className="text-[11.5px] text-[#6E685F] mt-0.5 truncate">
                    {resolvedTagline}
                  </div>
                )}
              </div>
            </div>
            {(company?.company_email || company?.company_website) && (
              <div className="text-[11px] text-[#6E685F] sm:text-right leading-snug">
                {company?.company_email && <div>{company.company_email}</div>}
                {company?.company_website && <div>{company.company_website}</div>}
              </div>
            )}
          </div>
        )}

        {/* Body */}
        <div className={compact ? "p-4 space-y-3" : "p-5 sm:p-6 space-y-4"}>
          {children}

          {resolvedSig && (
            <div className="pt-3 border-t border-[#EEE8DC] text-[12.5px] text-[#4A4540] whitespace-pre-line leading-relaxed">
              {resolvedSig}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="bg-[#FAF7F1] px-5 py-3 border-t border-[#EAE4D8] text-[11px] text-[#7A736A] text-center whitespace-pre-line leading-relaxed">
          {resolvedFooter}
        </div>
      </div>
    </div>
  );
}
