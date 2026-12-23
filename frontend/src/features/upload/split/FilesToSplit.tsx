"use client";

import { Panel, PanelHeader } from "@/components/ui/Panel";
import { StatusDot, type StatusTone } from "@/components/ui/StatusDot";
import { Table, Td, Th, Tr } from "@/components/ui/Table";
import { TextButton } from "@/components/ui/TextButton";
import type { SourceRow } from "@/lib/api/types";
import { formatCount } from "@/lib/format";
import { SPLIT_TEXT } from "./strings";

const words = SPLIT_TEXT.queue;

interface FilesToSplitProps {
  files: readonly SourceRow[];
  onOpen: (sourceId: string) => void;
  onChange: (sourceId: string) => void;
}

function statusOf(file: SourceRow): { tone: StatusTone; label: string } {
  if (file.state === "reading") return { tone: "neutral", label: words.reading };
  if (file.state === "splitting") return { tone: "neutral", label: words.splitting };
  if (file.state === "failed") return { tone: "bad", label: words.failed };
  if (file.state === "placing") return { tone: "ok", label: words.ready };
  return { tone: "warn", label: words.found(file.notes) };
}

function FileActions({ file, onOpen, onChange }: Pick<FilesToSplitProps, "onOpen" | "onChange"> & { file: SourceRow }) {
  if (file.state === "reading" || file.state === "splitting") return null;
  const placing = file.state === "placing";
  return (
    <>
      <TextButton className="text-subhead" aria-label={placing ? words.addLabel(file.file_name) : words.splitLabel(file.file_name)} onClick={() => onOpen(file.id)}>
        {placing ? words.add : words.split}
      </TextButton>
      {placing ? (
        <TextButton className="text-subhead" aria-label={words.changeLabel(file.file_name)} onClick={() => onChange(file.id)}>
          {words.change}
        </TextButton>
      ) : null}
    </>
  );
}

export function FilesToSplit({ files, onOpen, onChange }: FilesToSplitProps) {
  if (files.length === 0) return null;
  return (
    <Panel aria-label={words.title}>
      <PanelHeader title={words.title} />
      <Table label={words.title} stacked>
        <thead>
          <tr>
            <Th>{words.file}</Th>
            <Th>{words.from}</Th>
            <Th>{words.pages}</Th>
            <Th>{words.status}</Th>
          </tr>
        </thead>
        <tbody>
          {files.map((file) => {
            const status = statusOf(file);
            return (
              <Tr key={file.id}>
                <Td part="title" className="font-medium wrap-anywhere">
                  {file.file_name}
                </Td>
                <Td>{words.channels[file.channel]}</Td>
                <Td className="tabular-nums">{formatCount(file.pages)}</Td>
                <Td>
                  <span className="flex flex-wrap items-center gap-x-4 gap-y-1">
                    <StatusDot tone={status.tone}>{status.label}</StatusDot>
                    <FileActions file={file} onOpen={onOpen} onChange={onChange} />
                  </span>
                </Td>
              </Tr>
            );
          })}
        </tbody>
      </Table>
    </Panel>
  );
}
