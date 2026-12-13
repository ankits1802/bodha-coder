"use client";

import { useState } from "react";
import { ConfirmDialog } from "@/components/shared/ConfirmDialog";
import { showToast } from "@/components/shared/toast/toastStore";
import { Button } from "@/components/ui/Button";
import { StatusDot, type StatusTone } from "@/components/ui/StatusDot";
import { useAction } from "@/hooks/useAction";
import { inviteProviderToSignIn, removeProviderSignIn, resendProviderInvite, resetProviderTwoStep } from "@/lib/api/practice";
import type { Provider, ProviderSignIn } from "@/lib/api/types";
import { PROVIDER_TEXT } from "./strings";

const WORDS = PROVIDER_TEXT.signIn;
const TONES: Record<ProviderSignIn, StatusTone> = { invited: "warn", active: "ok", blocked: "bad" };

export type SignInStep = "invite" | "resend" | null;

export function signInStep(provider: Provider): SignInStep {
  if (provider.sign_in === "invited") return "resend";
  if (provider.sign_in === null && provider.active && provider.email) return "invite";
  return null;
}

interface ProviderSignInCellProps {
  provider: Provider;
  onChanged: () => void;
}

export function ProviderSignInCell({ provider, onChanged }: ProviderSignInCellProps) {
  const step = signInStep(provider);
  const [confirming, setConfirming] = useState(false);
  const send = useAction(() => (step === "resend" ? resendProviderInvite(provider.id) : inviteProviderToSignIn(provider.id)));
  const remove = useAction(() => removeProviderSignIn(provider.id));
  const reset = useAction(() => resetProviderTwoStep(provider.id));

  async function invite(): Promise<void> {
    const outcome = await send.run();
    showToast(outcome.ok ? WORDS.sent(provider.name) : outcome.error);
    if (outcome.ok) onChanged();
  }

  async function resetTwoStep(): Promise<void> {
    const outcome = await reset.run();
    showToast(outcome.ok ? WORDS.twoStepReset(provider.name) : outcome.error);
  }

  async function confirmRemove(): Promise<void> {
    const outcome = await remove.run();
    if (!outcome.ok) return;
    setConfirming(false);
    showToast(WORDS.removed(provider.name));
    onChanged();
  }

  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
      {provider.sign_in ? <StatusDot size="cell" tone={TONES[provider.sign_in]}>{WORDS.states[provider.sign_in]}</StatusDot> : null}
      {step ? (
        <Button
          variant="plain"
          size="sm"
          pending={send.pending}
          aria-label={step === "resend" ? WORDS.resendFor(provider.name) : WORDS.inviteFor(provider.name)}
          onClick={() => void invite()}
        >
          {step === "resend" ? WORDS.resend : WORDS.invite}
        </Button>
      ) : null}
      {provider.sign_in === "active" ? (
        <Button variant="plain" size="sm" pending={reset.pending} aria-label={WORDS.resetTwoStepFor(provider.name)} onClick={() => void resetTwoStep()}>
          {WORDS.resetTwoStep}
        </Button>
      ) : null}
      {provider.sign_in ? (
        <Button variant="plain" size="sm" aria-label={WORDS.removeFor(provider.name)} onClick={() => setConfirming(true)}>
          {WORDS.remove}
        </Button>
      ) : null}
      {provider.sign_in_email ? <span className="basis-full text-footnote break-all text-secondary">{WORDS.otherEmail(provider.sign_in_email)}</span> : null}
      <ConfirmDialog
        open={confirming}
        title={WORDS.confirm.title(provider.name)}
        description={WORDS.confirm.description}
        confirmLabel={WORDS.confirm.action}
        cancelLabel={WORDS.confirm.cancel}
        destructive
        pending={remove.pending}
        error={remove.error}
        onConfirm={() => void confirmRemove()}
        onClose={() => {
          remove.clearError();
          setConfirming(false);
        }}
      />
    </div>
  );
}
