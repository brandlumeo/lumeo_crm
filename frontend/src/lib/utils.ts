import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

import type { UserSummary } from "@/lib/types";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

// ── Workspace base currency ──────────────────────────────────────────────────
// The company's currency (Settings → Currency) drives formatINR/formatCompactINR.
// It is cached in localStorage so a page refresh formats amounts correctly before
// /companies/current/ has answered; INR is the fallback when nothing is known yet.
const BASE_CURRENCY_KEY = "lumeo_base_currency";
const DEFAULT_BASE_CURRENCY = "INR";
let baseCurrencyEpoch = 0;
const baseCurrencyListeners = new Set<() => void>();

export function getBaseCurrency(): string {
  if (typeof window === "undefined") return DEFAULT_BASE_CURRENCY;
  return (window as any).__CRM_CURRENCY__ || DEFAULT_BASE_CURRENCY;
}

/**
 * Apply the currency cached by a previous visit. Called once after hydration
 * (never during render) so server and first client render both use the default.
 */
export function loadCachedBaseCurrency() {
  if (typeof window === "undefined" || (window as any).__CRM_CURRENCY__) return;
  let cached: string | null = null;
  try {
    cached = localStorage.getItem(BASE_CURRENCY_KEY);
  } catch {
    // storage unavailable (private mode etc.)
  }
  if (cached) setBaseCurrency(cached);
}

/**
 * Record the workspace currency. When it differs from what the page has been
 * formatting with and `rerender` is true, subscribers (CurrencyBoundary) remount
 * the page so already-rendered amounts pick up the new currency.
 */
export function setBaseCurrency(code: string | null | undefined, { rerender = true } = {}) {
  if (typeof window === "undefined") return;
  const next = (code || "").trim().toUpperCase();
  if (!next) return;
  const changed = next !== getBaseCurrency();
  (window as any).__CRM_CURRENCY__ = next;
  try {
    localStorage.setItem(BASE_CURRENCY_KEY, next);
  } catch {
    // storage unavailable
  }
  if (changed && rerender) {
    baseCurrencyEpoch += 1;
    baseCurrencyListeners.forEach((listener) => listener());
  }
}

export function clearBaseCurrency() {
  if (typeof window === "undefined") return;
  delete (window as any).__CRM_CURRENCY__;
  try {
    localStorage.removeItem(BASE_CURRENCY_KEY);
  } catch {
    // storage unavailable
  }
}

export function subscribeBaseCurrency(listener: () => void) {
  baseCurrencyListeners.add(listener);
  return () => {
    baseCurrencyListeners.delete(listener);
  };
}

export function getBaseCurrencyEpoch() {
  return baseCurrencyEpoch;
}

export function formatINR(amount: number, overrideCurrency?: string): string {
  const currencyCode = overrideCurrency || getBaseCurrency();
  try {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: currencyCode,
      maximumFractionDigits: 0,
    }).format(amount);
  } catch(e) {
    return new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency: "INR",
      maximumFractionDigits: 0,
    }).format(amount);
  }
}

export function formatCurrency(amount: number, currencyCode: string = "USD"): string {
  try {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: currencyCode,
      maximumFractionDigits: 2,
    }).format(amount);
  } catch (e) {
    // Fallback if currency code is invalid
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: "USD",
      maximumFractionDigits: 2,
    }).format(amount);
  }
}

export function formatCompactINR(amount: number): string {
  const currencyCode = getBaseCurrency();
  try {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: currencyCode,
      notation: "compact",
      maximumFractionDigits: 2,
    }).format(amount);
  } catch (e) {
    return new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency: "INR",
      notation: "compact",
      maximumFractionDigits: 2,
    }).format(amount);
  }
}

export function formatShortDate(value: string) {
  return new Intl.DateTimeFormat("en-IN", {
    month: "short",
    day: "numeric",
  }).format(new Date(value));
}

export function formatLongDate(value: Date) {
  return new Intl.DateTimeFormat("en-IN", {
    weekday: "long",
    month: "long",
    day: "numeric",
    year: "numeric",
  }).format(value);
}

export function formatDateTime(value: string) {
  return new Intl.DateTimeFormat("en-IN", {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(value));
}

export function formatRelativeDays(value: string | null) {
  if (!value) {
    return null;
  }

  const now = Date.now();
  const target = new Date(value).getTime();
  const diff = target - now;
  const days = Math.floor(diff / (1000 * 60 * 60 * 24));

  if (days < 0) {
    return `${Math.abs(days)} days overdue`;
  }
  if (days === 0) {
    return "Ends today";
  }
  if (days === 1) {
    return "1 day remaining";
  }
  return `${days} days remaining`;
}

export function getDisplayName(
  user?: Pick<UserSummary, "first_name" | "last_name" | "username"> | null,
) {
  if (!user) {
    return "";
  }

  const fullName = `${user.first_name} ${user.last_name}`.trim();
  return fullName || user.username;
}

export function getInitials(value: string) {
  const parts = value.split(/\s+/).filter(Boolean).slice(0, 2);
  if (parts.length === 0) {
    return "LU";
  }
  return parts.map((part) => part[0]?.toUpperCase() ?? "").join("");
}

export function toNumber(amount: string | number) {
  const numeric =
    typeof amount === "number"
      ? amount
      : Number.parseFloat(amount.replace(/[^0-9.-]/g, ""));
  return Number.isFinite(numeric) ? numeric : 0;
}

export function amountToWords(amount: number | string, currencyCode: string = "INR"): string {
  const parsed = typeof amount === "number" ? amount : Number.parseFloat(String(amount || "0"));
  if (!Number.isFinite(parsed)) return "";
  const num = Math.round(parsed * 100) / 100;
  const currency = (currencyCode || "INR").toUpperCase();

  const currUnits: Record<string, [string, string]> = {
    INR: ["Rupees", "Paise"],
    USD: ["US Dollars", "Cents"],
    EUR: ["Euros", "Cents"],
    GBP: ["Pounds Sterling", "Pence"],
    AED: ["UAE Dirhams", "Fils"],
    CAD: ["Canadian Dollars", "Cents"],
    AUD: ["Australian Dollars", "Cents"],
    SGD: ["Singapore Dollars", "Cents"],
  };
  const [mainUnit, subUnit] = currUnits[currency] || [currency, "Cents"];

  if (num <= 0) {
    return `Zero ${mainUnit} Only`;
  }

  const ones = [
    "", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
    "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
    "Seventeen", "Eighteen", "Nineteen",
  ];
  const tens = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"];

  const twoDigits = (n: number): string => {
    if (n < 20) return ones[n] || "";
    return (tens[Math.floor(n / 10)] || "") + (n % 10 === 0 ? "" : ` ${ones[n % 10]}`);
  };

  const threeDigits = (n: number): string => {
    const h = Math.floor(n / 100);
    const rem = n % 100;
    let res = "";
    if (h > 0) res += `${ones[h]} Hundred`;
    if (rem > 0) res += (res ? " " : "") + twoDigits(rem);
    return res;
  };

  const intPart = Math.floor(num);
  const decPart = Math.round((num - intPart) * 100);
  const parts: string[] = [];

  if (intPart === 0) {
    parts.push("Zero");
  } else if (currency === "INR") {
    const crores = Math.floor(intPart / 10000000);
    const remAfterCrores = intPart % 10000000;
    const lakhs = Math.floor(remAfterCrores / 100000);
    const remAfterLakhs = remAfterCrores % 100000;
    const thousands = Math.floor(remAfterLakhs / 1000);
    const rem = remAfterLakhs % 1000;
    if (crores > 0) parts.push(`${twoDigits(crores)} Crore`);
    if (lakhs > 0) parts.push(`${twoDigits(lakhs)} Lakh`);
    if (thousands > 0) parts.push(`${twoDigits(thousands)} Thousand`);
    if (rem > 0) parts.push(threeDigits(rem));
  } else {
    const billions = Math.floor(intPart / 1000000000);
    const remAfterBillions = intPart % 1000000000;
    const millions = Math.floor(remAfterBillions / 1000000);
    const remAfterMillions = remAfterBillions % 1000000;
    const thousands = Math.floor(remAfterMillions / 1000);
    const rem = remAfterMillions % 1000;
    if (billions > 0) parts.push(`${threeDigits(billions)} Billion`);
    if (millions > 0) parts.push(`${threeDigits(millions)} Million`);
    if (thousands > 0) parts.push(`${threeDigits(thousands)} Thousand`);
    if (rem > 0) parts.push(threeDigits(rem));
  }

  let res = `${parts.join(" ").trim()} ${mainUnit}`;
  if (decPart > 0) {
    res += ` and ${twoDigits(decPart)} ${subUnit}`;
  }
  return `${res} Only`;
}

export function buildSparkPath(values: number[], width = 200, height = 32) {
  if (values.length === 0) {
    return `M0,${height / 2} L${width},${height / 2}`;
  }

  const min = Math.min(...values);
  const max = Math.max(...values);
  const range = max - min || 1;

  return values
    .map((value, index) => {
      const x = (index / Math.max(values.length - 1, 1)) * width;
      const y = height - ((value - min) / range) * (height - 4) - 2;
      return `${index === 0 ? "M" : "L"}${x},${y}`;
    })
    .join(" ");
}

export function getMediaUrl(path: string | null | undefined): string {
  if (!path) return "";
  if (path.startsWith("http")) return path;
  
  const apiUrl = process.env.NEXT_PUBLIC_API_URL?.trim() || "http://127.0.0.1:8000/api/v1";
  const baseUrl = apiUrl.replace("/api/v1", "");
  
  return `${baseUrl}${path.startsWith("/") ? path : `/${path}`}`;
}
