import { request, requestNothing } from "./client";
import type { BillingProvider, PlanCatalog, PlanStatus, RedirectLink, ServiceTier } from "./types";

export const PLAN_CATALOG_PATH = "/api/plans";

export function getPlanCatalog(): Promise<PlanCatalog> {
  return request<PlanCatalog>(PLAN_CATALOG_PATH, { auth: "none" });
}

export function getPlanStatus(): Promise<PlanStatus> {
  return request<PlanStatus>("/api/plan");
}

export function startCheckout(tier: ServiceTier, provider?: BillingProvider): Promise<RedirectLink> {
  return request<RedirectLink>("/api/plan/checkout", { body: provider ? { tier, provider } : { tier } });
}

export function confirmPayPal(setupToken: string, state: string): Promise<void> {
  return requestNothing("/api/plan/paypal/confirm", { body: { setup_token: setupToken, state } });
}

export function chooseTier(tier: ServiceTier): Promise<void> {
  return requestNothing("/api/plan/tier", { method: "PUT", body: { tier } });
}

export function openBillingPortal(): Promise<RedirectLink> {
  return request<RedirectLink>("/api/plan/portal", { method: "POST" });
}

export function cancelSubscription(): Promise<void> {
  return requestNothing("/api/plan/cancel", { method: "POST" });
}
