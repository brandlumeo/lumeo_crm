"use client";

import { Fragment, useEffect, useSyncExternalStore } from "react";

import { getBaseCurrencyEpoch, loadCachedBaseCurrency, subscribeBaseCurrency } from "@/lib/utils";

/**
 * Amounts are formatted with the workspace currency at render time. When the
 * currency becomes known after the page rendered (cached value applied after
 * hydration, the company loading on a new device, or a change made elsewhere),
 * remount the page so every amount is re-formatted.
 */
export function CurrencyBoundary({ children }: { children: React.ReactNode }) {
  const epoch = useSyncExternalStore(subscribeBaseCurrency, getBaseCurrencyEpoch, () => 0);

  useEffect(() => {
    loadCachedBaseCurrency();
  }, []);

  return <Fragment key={epoch}>{children}</Fragment>;
}
