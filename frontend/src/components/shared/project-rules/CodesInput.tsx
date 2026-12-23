"use client";

import type { ClipboardEvent } from "react";
import type { FieldControlProps } from "@/components/ui/Field";
import { Input } from "@/components/ui/Input";
import { onOneLine } from "./ruleWords";

interface CodesInputProps extends FieldControlProps {
  value: string;
  onChange: (value: string) => void;
}

export function CodesInput({ value, onChange, ...control }: CodesInputProps) {
  function paste(event: ClipboardEvent<HTMLInputElement>): void {
    const pasted = event.clipboardData.getData("text");
    const line = onOneLine(pasted);
    if (line === pasted) return;
    event.preventDefault();
    const { selectionStart, selectionEnd } = event.currentTarget;
    onChange(`${value.slice(0, selectionStart ?? value.length)}${line}${value.slice(selectionEnd ?? value.length)}`);
  }

  return <Input {...control} value={value} onPaste={paste} onChange={(event) => onChange(event.target.value)} />;
}
