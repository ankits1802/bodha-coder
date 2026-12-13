import { Button } from "@/components/ui/Button";
import { Table, Td, Th, Tr } from "@/components/ui/Table";
import { TextButton } from "@/components/ui/TextButton";
import type { Provider } from "@/lib/api/types";
import { usableChannel } from "@/lib/channels";
import { FORMAT_WORDS } from "@/lib/format";
import { CHANNEL_LABELS } from "@/lib/labels";
import { ProviderSignInCell } from "./ProviderSignInCell";
import { PROVIDER_TEXT } from "./strings";

interface ProvidersTableProps {
  providers: Provider[];
  placeNames: Map<string, string>;
  canSendTexts: boolean;
  onEdit: (provider: Provider) => void;
  onRemove: (provider: Provider) => void;
  onChanged: () => void;
}

const PINNED = "sticky right-0 z-1 bg-surface";

function placeOf(code: string | null, placeNames: Map<string, string>): string {
  if (!code) return FORMAT_WORDS.empty;
  return placeNames.get(code) ?? code;
}

export function ProvidersTable({ providers, placeNames, canSendTexts, onEdit, onRemove, onChanged }: ProvidersTableProps) {
  const columns = PROVIDER_TEXT.columns;
  return (
    <Table label={PROVIDER_TEXT.tableLabel} minWidth="md" pinned="end">
      <thead>
        <tr>
          <Th>{columns.name}</Th>
          <Th>{columns.npi}</Th>
          <Th>{columns.place}</Th>
          <Th>{columns.channel}</Th>
          <Th>{columns.signIn}</Th>
          <Th className={PINNED} data-pinned="end">
            <span className="sr-only">{columns.edit}</span>
          </Th>
        </tr>
      </thead>
      <tbody>
        {providers.map((provider) => (
          <Tr key={provider.id} className={provider.active ? "" : "text-secondary"}>
            <Td className="whitespace-nowrap">
              <span className="font-medium">{provider.name}</span>
              <span className="ml-1.5 rounded-chip bg-chip px-1.5 py-px text-micro font-semibold text-label-soft">
                {provider.credential}
              </span>
              {provider.active ? null : <span className="ml-2 text-footnote">{PROVIDER_TEXT.inactive}</span>}
              <span className="block text-footnote text-secondary">
                <span className="sr-only">{columns.specialty}: </span>
                {provider.specialty ?? FORMAT_WORDS.empty}
              </span>
            </Td>
            <Td className="whitespace-nowrap tabular-nums">
              {provider.npi ?? (
                <TextButton tone="warn" onClick={() => onEdit(provider)}>
                  {PROVIDER_TEXT.addNpi}
                </TextButton>
              )}
            </Td>
            <Td className="whitespace-nowrap text-secondary">{placeOf(provider.place_code, placeNames)}</Td>
            <Td className="whitespace-nowrap text-secondary">{CHANNEL_LABELS[usableChannel(provider.channel, canSendTexts)]}</Td>
            <Td>
              <ProviderSignInCell provider={provider} onChanged={onChanged} />
            </Td>
            <Td className={`${PINNED} text-right whitespace-nowrap`} data-pinned="end">
              <Button variant="plain" size="sm" aria-label={PROVIDER_TEXT.editFor(provider.name)} onClick={() => onEdit(provider)}>
                {columns.edit}
              </Button>
              <Button variant="plain" size="sm" aria-label={PROVIDER_TEXT.removeFor(provider.name)} onClick={() => onRemove(provider)}>
                {PROVIDER_TEXT.remove}
              </Button>
            </Td>
          </Tr>
        ))}
      </tbody>
    </Table>
  );
}
