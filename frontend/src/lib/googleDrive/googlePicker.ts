import { NOTE_TYPES } from "@/lib/noteFiles";
import { FOLDER_TYPE, GOOGLE_DOC_TYPE, sizeOf, textOf, type DriveItem } from "./driveItem";
import type { CodeResponse, DocsView, GoogleNamespace, PickerBuilder, PickerNamespace, PickerResponse, ShownPicker } from "./googleScripts";

export const DRIVE_FILE_SCOPE = "https://www.googleapis.com/auth/drive.file";
export const PICKABLE_TYPES = [...NOTE_TYPES, GOOGLE_DOC_TYPE, FOLDER_TYPE] as const;
const MY_DRIVE = "root";
const POPUP_CLOSED = "popup_closed";
const SIZE_FIELD = "sizeBytes";

export interface PickerSettings {
  client_id: string;
  api_key: string;
  app_id: string;
}

export interface PickerWords {
  title: string;
  myDrive: string;
  sharedWithMe: string;
  sharedDrives: string;
}

export interface PickerPlace {
  id: string;
  name: string;
}

export interface OpenPicker {
  picked: Promise<DriveItem[] | null>;
  close(): void;
}

export class GoogleWindowError extends Error {
  constructor(type: string) {
    super(type);
    this.name = "GoogleWindowError";
  }
}

export class GooglePickerError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "GooglePickerError";
  }
}

function grantedCode(response: CodeResponse): string | null {
  if (response.error || !response.code) return null;
  return (response.scope ?? "").split(" ").includes(DRIVE_FILE_SCOPE) ? response.code : null;
}

export function requestDriveCode(google: GoogleNamespace, clientId: string): Promise<string | null> {
  return new Promise((resolve, reject) => {
    const client = google.accounts.oauth2.initCodeClient({
      client_id: clientId,
      scope: DRIVE_FILE_SCOPE,
      include_granted_scopes: false,
      ux_mode: "popup",
      callback: (response) => resolve(grantedCode(response)),
      error_callback: (error) => (error.type === POPUP_CLOSED ? resolve(null) : reject(new GoogleWindowError(error.type))),
    });
    client.requestCode();
  });
}

function itemOf(picker: PickerNamespace, document: unknown): DriveItem {
  const fields = (document ?? {}) as Record<string, unknown>;
  const id = textOf(fields[picker.Document.ID]);
  const name = textOf(fields[picker.Document.NAME]);
  const mimeType = textOf(fields[picker.Document.MIME_TYPE]);
  if (!id || !name || !mimeType) throw new GooglePickerError("The Picker returned an item without an id, name or type");
  return { id, name, mimeType, sizeBytes: sizeOf(fields[SIZE_FIELD]) };
}

function pickedItems(picker: PickerNamespace, response: PickerResponse): DriveItem[] {
  const documents = response[picker.Response.DOCUMENTS];
  return Array.isArray(documents) ? documents.map((document) => itemOf(picker, document)) : [];
}

function listView(picker: PickerNamespace, label: string): DocsView {
  return new picker.DocsView(picker.ViewId.DOCS).setMode(picker.DocsViewMode.LIST).setLabel(label);
}

function driveViews(picker: PickerNamespace, words: PickerWords, within: PickerPlace | null): DocsView[] {
  if (within) return [listView(picker, within.name).setParent(within.id).setIncludeFolders(true).setSelectFolderEnabled(true)];
  return [
    listView(picker, words.myDrive).setParent(MY_DRIVE).setIncludeFolders(true).setSelectFolderEnabled(true),
    listView(picker, words.sharedWithMe).setOwnedByMe(false).setSelectFolderEnabled(true),
    listView(picker, words.sharedDrives).setEnableDrives(true).setIncludeFolders(true).setSelectFolderEnabled(true),
  ];
}

function holdPageScroll(): () => void {
  const page = document.documentElement;
  const before = page.style.overflow;
  page.style.overflow = "hidden";
  let held = true;
  return () => {
    if (held) page.style.overflow = before;
    held = false;
  };
}

interface PickerAnswer {
  picked: Promise<DriveItem[] | null>;
  settle(items: DriveItem[] | null): void;
  fail(error: unknown): void;
}

function pickerAnswer(release: () => void): PickerAnswer {
  let resolvePicked: (items: DriveItem[] | null) => void = () => undefined;
  let rejectPicked: (error: unknown) => void = () => undefined;
  const picked = new Promise<DriveItem[] | null>((resolve, reject) => {
    resolvePicked = resolve;
    rejectPicked = reject;
  });
  return {
    picked,
    settle: (items) => {
      release();
      resolvePicked(items);
    },
    fail: (error) => {
      release();
      rejectPicked(error);
    },
  };
}

function answerFrom(picker: PickerNamespace, answer: PickerAnswer): (response: PickerResponse) => void {
  return (response) => {
    const action = response[picker.Response.ACTION];
    if (action === picker.Action.PICKED) {
      try {
        answer.settle(pickedItems(picker, response));
      } catch (error) {
        answer.fail(error);
      }
    } else if (action === picker.Action.CANCEL) answer.settle(null);
    else if (action === picker.Action.ERROR) answer.fail(new GooglePickerError("The Google Picker failed"));
  };
}

function pickerBuilder(picker: PickerNamespace, settings: PickerSettings, token: string, words: PickerWords, within: PickerPlace | null): PickerBuilder {
  const builder = new picker.PickerBuilder()
    .setAppId(settings.app_id)
    .setDeveloperKey(settings.api_key)
    .setOAuthToken(token)
    .setOrigin(window.location.origin)
    .setTitle(words.title)
    .setSelectableMimeTypes(PICKABLE_TYPES.join(","))
    .enableFeature(picker.Feature.MULTISELECT_ENABLED);
  for (const view of driveViews(picker, words, within)) builder.addView(view);
  return builder;
}

export function openPicker(google: GoogleNamespace, settings: PickerSettings, token: string, words: PickerWords, within: PickerPlace | null = null): OpenPicker {
  const { picker } = google;
  const releaseScroll = holdPageScroll();
  const answer = pickerAnswer(releaseScroll);
  let shown: ShownPicker;
  try {
    shown = pickerBuilder(picker, settings, token, words, within).setCallback(answerFrom(picker, answer)).build();
    shown.setVisible(true);
  } catch (error) {
    releaseScroll();
    throw error;
  }
  return {
    picked: answer.picked,
    close: () => {
      answer.settle(null);
      shown.setVisible(false);
      shown.dispose();
    },
  };
}
