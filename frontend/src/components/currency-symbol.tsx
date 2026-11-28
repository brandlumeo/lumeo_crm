"use client";

import { Banknote, DollarSign, Euro, IndianRupee, PoundSterling, type LucideProps } from "lucide-react";

import { currencySymbol } from "@/lib/currency";
import { useCurrentCompany } from "@/lib/queries";
import { getBaseCurrency } from "@/lib/utils";

/** The company's currency (Settings → Currency) as a code and display symbol; INR until known. */
export function useBaseCurrency() {
  const { data: company } = useCurrentCompany();
  const code = (company?.currency || getBaseCurrency()).toUpperCase();
  return { code, symbol: currencySymbol(code) };
}

const CURRENCY_ICONS: Record<string, React.ComponentType<LucideProps>> = {
  INR: IndianRupee,
  USD: DollarSign,
  AUD: DollarSign,
  CAD: DollarSign,
  SGD: DollarSign,
  EUR: Euro,
  GBP: PoundSterling,
};

/** Drop-in for the IndianRupee icon: shows the icon of `currency`, or of the company currency. */
export function CurrencyIcon({ currency, ...props }: LucideProps & { currency?: string }) {
  const { code } = useBaseCurrency();
  const Icon = CURRENCY_ICONS[(currency || code).toUpperCase()] ?? Banknote;
  return <Icon {...props} />;
}
