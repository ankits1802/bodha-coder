"use client";

import { useCallback, useEffect, useEffectEvent, useRef, useState } from "react";
import type { RemoteStatus } from "@/components/ui/RemoteView";
import { messageOf } from "@/lib/api/errors";
import { holdRemote, readRemote, watchRemote, writeRemote } from "./remoteCache";

type Settled<T> = Exclude<RemoteStatus<T>, { status: "loading" }>;

interface Snapshot<T> {
  key: string;
  round: number;
  state: Settled<T>;
}

export interface Remote<T> {
  state: RemoteStatus<T>;
  refreshing: boolean;
  reload: () => void;
  replace: (data: T) => void;
  edit: (change: (data: T) => T) => void;
}

const LOADING = { status: "loading" } as const;
const UNSET = -1;

function failedLoad<T>(previous: Snapshot<T> | null, key: string, round: number, error: string): Snapshot<T> {
  if (previous === null || previous.key !== key || previous.state.status !== "success") return { key, round, state: { status: "error", error } };
  return { key, round, state: { status: "success", data: previous.state.data, reloadError: error } };
}

function written<T>(previous: Snapshot<T> | null, key: string, data: T): Snapshot<T> {
  const same = previous !== null && previous.key === key;
  if (same && previous.state.status === "success" && previous.state.data === data) return previous;
  return { key, round: same ? previous.round : UNSET, state: { status: "success", data } };
}

export function useRemote<T>(key: string | null, load: () => Promise<T>, keepSeconds = 0): Remote<T> {
  const [round, setRound] = useState(0);
  const [snapshot, setSnapshot] = useState<Snapshot<T> | null>(null);
  const forced = useRef(false);
  const shown = useRef<Snapshot<T> | null>(null);
  const fetchData = useEffectEvent((target: string, join: boolean) => holdRemote(target, load, keepSeconds, join));

  useEffect(() => {
    shown.current = snapshot;
  }, [snapshot]);

  useEffect(() => {
    if (key === null) return;
    const fresh = forced.current;
    forced.current = false;
    const hit = fresh ? undefined : readRemote<T>(key);
    if (hit !== undefined) {
      setSnapshot({ key, round, state: { status: "success", data: hit } });
      return;
    }
    const held = fetchData(key, !fresh);
    let live = true;
    held.promise.then(
      (data) => {
        if (live) setSnapshot({ key, round, state: { status: "success", data } });
      },
      (error: unknown) => {
        if (live) setSnapshot((previous) => failedLoad(previous, key, round, messageOf(error)));
      },
    );
    return () => {
      live = false;
      held.release();
    };
  }, [key, round]);

  useEffect(() => {
    if (key === null) return;
    return watchRemote(key, () => {
      const data = readRemote<T>(key);
      if (data !== undefined) setSnapshot((previous) => written(previous, key, data));
    });
  }, [key]);

  const reload = useCallback(() => {
    forced.current = true;
    setRound((value) => value + 1);
  }, []);
  const show = useCallback(
    (next: Snapshot<T>, data: T) => {
      shown.current = next;
      writeRemote(next.key, data);
      setSnapshot(next);
    },
    [],
  );
  const replace = useCallback(
    (data: T) => {
      if (key !== null) show({ key, round, state: { status: "success", data } }, data);
    },
    [key, round, show],
  );
  const edit = useCallback(
    (change: (data: T) => T) => {
      const base = shown.current;
      if (key === null || base === null || base.key !== key || base.state.status !== "success") return;
      const data = change(base.state.data);
      show({ key, round: base.round, state: { status: "success", data } }, data);
    },
    [key, show],
  );

  const current = snapshot !== null && snapshot.key === key;
  const cached = !current && key !== null ? readRemote<T>(key) : undefined;
  const state: RemoteStatus<T> = current ? snapshot.state : cached !== undefined ? { status: "success", data: cached } : LOADING;
  return { state, refreshing: current && snapshot.round !== round, reload, replace, edit };
}
