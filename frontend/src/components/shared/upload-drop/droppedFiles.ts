"use client";

import { useEffect, useEffectEvent } from "react";

type Receiver = (files: File[]) => void;

let pending: File[] = [];
let receiver: Receiver | null = null;

export function handOffFiles(files: File[]): boolean {
  if (files.length === 0) return false;
  if (receiver) {
    receiver(files);
    return true;
  }
  pending = [...pending, ...files];
  return false;
}

export function takeDroppedFiles(): File[] {
  const taken = pending;
  pending = [];
  return taken;
}

export function receiveDroppedFiles(next: Receiver): () => void {
  receiver = next;
  const waiting = takeDroppedFiles();
  if (waiting.length > 0) queueMicrotask(() => next(waiting));
  return () => {
    if (receiver === next) receiver = null;
  };
}

export function useDroppedFiles(onFiles: Receiver): void {
  const deliver = useEffectEvent(onFiles);
  useEffect(() => receiveDroppedFiles((files) => deliver(files)), []);
}
