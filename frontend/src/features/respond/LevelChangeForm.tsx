"use client";

import { useId, useState } from "react";
import { LevelLadder } from "@/components/shared/level-ladder/LevelLadder";
import { Button } from "@/components/ui/Button";
import { Field } from "@/components/ui/Field";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { TextArea } from "@/components/ui/Input";
import { Panel } from "@/components/ui/Panel";
import { RadioOption } from "@/components/ui/RadioOption";
import type { StatusTone } from "@/components/ui/StatusDot";
import type { LevelAnswer, LevelChangeBody, LevelChangeView, SignatureView } from "@/lib/api/types";
import { ProviderSignature } from "./ProviderSignature";
import { RESPOND_TEXT } from "./strings";
import { useProviderSigning, type ProviderSigning } from "./useProviderSigning";

export type LevelReply = Pick<LevelChangeBody, "answer" | "comment" | "confirmed" | "attestation">;

interface LevelChangeFormProps {
  change: LevelChangeView;
  attestation: string;
  pending: boolean;
  error: string | null;
  remembered: SignatureView | null;
  providerName: string;
  onSend: (reply: LevelReply, signing: ProviderSigning) => void;
}

export function levelReply(answer: LevelAnswer | null, comment: string, confirmed: boolean, attestation: string): LevelReply | null {
  const said = comment.trim();
  if (answer === null || !confirmed) return null;
  return { answer, comment: said === "" ? null : said, confirmed, attestation };
}

export function answerLabel(answer: LevelAnswer, change: LevelChangeView): string {
  const words = RESPOND_TEXT.levelAnswers;
  if (answer === "accept") return words.accept(change.approved ?? RESPOND_TEXT.noLevel);
  if (answer === "approve") return words.approve(change.approved ?? RESPOND_TEXT.noLevel);
  if (answer === "keep") return words.keep(change.billed ?? RESPOND_TEXT.noLevel);
  return words.addendum;
}

const BILLED_TONES: Record<LevelChangeView["direction"], StatusTone> = { lower: "bad", raise: "warn" };

function ChangeLadder({ change }: { change: LevelChangeView }) {
  const { billed, approved, steps } = change;
  if (!billed || !approved || !steps.includes(billed) || !steps.includes(approved)) return null;
  const tone = BILLED_TONES[change.direction];
  return <LevelLadder label={RESPOND_TEXT.ladder.label} codes={steps} billed={billed} suggested={approved} tone={tone} names={RESPOND_TEXT.ladder.names} />;
}

export function onlyAnswer(change: LevelChangeView): LevelAnswer | null {
  return change.answers.length === 1 ? (change.answers[0] ?? null) : null;
}

function AnswerChoices({ change, answer, onChoose }: { change: LevelChangeView; answer: LevelAnswer | null; onChoose: (answer: LevelAnswer) => void }) {
  const name = useId();
  return (
    <fieldset className="m-0 flex flex-col gap-2 border-0 p-0">
      <legend className="mb-1 p-0 text-subhead font-semibold">{RESPOND_TEXT.levelAnswer}</legend>
      {change.answers.map((option) => (
        <RadioOption key={option} name={name} value={option} checked={answer === option} onSelect={() => onChoose(option)}>
          {answerLabel(option, change)}
        </RadioOption>
      ))}
    </fieldset>
  );
}

export function LevelChangeForm(props: LevelChangeFormProps) {
  const { change, attestation, pending, error, remembered, providerName, onSend } = props;
  const only = onlyAnswer(change);
  const [chosen, setChosen] = useState<LevelAnswer | null>(null);
  const [comment, setComment] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const signing = useProviderSigning(remembered, providerName);
  const reply = signing.ready ? levelReply(only ?? chosen, comment, confirmed, attestation) : null;

  return (
    <Panel aria-label={RESPOND_TEXT.levelLabel} inset="card" className="flex flex-col gap-4">
      <ChangeLadder change={change} />
      <p className="m-0 text-body-lg whitespace-pre-line">{change.shown}</p>
      {only ? null : <AnswerChoices change={change} answer={chosen} onChoose={setChosen} />}
      <Field label={RESPOND_TEXT.levelComment} optional={RESPOND_TEXT.optional}>
        {(control) => <TextArea {...control} value={comment} onChange={(event) => setComment(event.target.value)} />}
      </Field>
      <ProviderSignature signing={signing} disabled={pending} />
      <label className="flex cursor-pointer items-center gap-3 text-body">
        <input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} className="size-5 flex-none accent-label" />
        {attestation}
      </label>
      {error ? <InlineAlert tone="bad">{error}</InlineAlert> : null}
      <Button variant="primary" size="lg" className="w-full" disabled={reply === null} pending={pending} onClick={() => reply && onSend(reply, signing)}>
        {only ? answerLabel(only, change) : RESPOND_TEXT.levelSend}
      </Button>
    </Panel>
  );
}
