import { NOTE_TYPES } from "@/lib/noteFiles";
import type { DocsView, GoogleNamespace, PickerNamespace, PickerResponse, ShownPicker, TokenResponse } from "./googleScripts";

export const DRIVE_FILE_SCOPE = "https://www.googleapis.com/auth/drive.file";
export const GOOGLE_DOC_TYPE = "application/vnd.google-apps.document";
export const PICKABLE_TYPES = [...NOTE_TYPES, GOOGLE_DOC_TYPE] as const;
const MY_DRIVE = "root";
const POPUP_CLOSED = "popup_closed";
const SIZE_FIELD = "sizeBytes";
const DIGITS = /^\d+$/;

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

export interface DriveItem {
  id: string;
  name: string;
  mimeType: string;
  sizeBytes: number | null;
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

function grantedToken(google: GoogleNamespace, response: TokenResponse): string | null {
  if (response.error || !response.access_token) return null;
  return google.accounts.oauth2.hasGrantedAllScopes(response, DRIVE_FILE_SCOPE) ? response.access_token : null;
}

export function requestDriveToken(google: GoogleNamespace, clientId: string): Promise<string | null> {
  return new Promise((resolve, reject) => {
    const client = google.accounts.oauth2.initTokenClient({
      client_id: clientId,
      scope: DRIVE_FILE_SCOPE,
      include_granted_scopes: false,
      callback: (response) => resolve(grantedToken(google, response)),
      error_callback: (error) => (error.type === POPUP_CLOSED ? resolve(null) : reject(new GoogleWindowError(error.type))),
    });
    client.requestAccessToken();
  });
}

function textOf(value: unknown): string | null {
  return typeof value === "string" && value.length > 0 ? value : null;
}

function sizeOf(value: unknown): number | null {
  if (typeof value === "number") return Number.isSafeInteger(value) && value >= 0 ? value : null;
  return typeof value === "string" && DIGITS.test(value) ? Number(value) : null;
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

function driveViews(picker: PickerNamespace, words: PickerWords): DocsView[] {
  return [
    listView(picker, words.myDrive).setParent(MY_DRIVE).setIncludeFolders(true).setSelectFolderEnabled(false),
    listView(picker, words.sharedWithMe).setOwnedByMe(false),
    listView(picker, words.sharedDrives).setEnableDrives(true).setIncludeFolders(true).setSelectFolderEnabled(false),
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

export function openPicker(google: GoogleNamespace, settings: PickerSettings, token: string, words: PickerWords): OpenPicker {
  const { picker } = google;
  const releaseScroll = holdPageScroll();
  let resolvePicked: (items: DriveItem[] | null) => void = () => undefined;
  let rejectPicked: (error: unknown) => void = () => undefined;
  const picked = new Promise<DriveItem[] | null>((resolve, reject) => {
    resolvePicked = resolve;
    rejectPicked = reject;
  });
  const settle = (items: DriveItem[] | null) => {
    releaseScroll();
    resolvePicked(items);
  };
  const fail = (error: unknown) => {
    releaseScroll();
    rejectPicked(error);
  };
  const answer = (response: PickerResponse) => {
    const action = response[picker.Response.ACTION];
    if (action === picker.Action.PICKED) {
      try {
        settle(pickedItems(picker, response));
      } catch (error) {
        fail(error);
      }
    } else if (action === picker.Action.CANCEL) settle(null);
    else if (action === picker.Action.ERROR) fail(new GooglePickerError("The Google Picker failed"));
  };
  const builder = new picker.PickerBuilder()
    .setAppId(settings.app_id)
    .setDeveloperKey(settings.api_key)
    .setOAuthToken(token)
    .setOrigin(window.location.origin)
    .setTitle(words.title)
    .setSelectableMimeTypes(PICKABLE_TYPES.join(","))
    .enableFeature(picker.Feature.MULTISELECT_ENABLED);
  for (const view of driveViews(picker, words)) builder.addView(view);
  let shown: ShownPicker;
  try {
    shown = builder.setCallback(answer).build();
    shown.setVisible(true);
  } catch (error) {
    releaseScroll();
    throw error;
  }
  return {
    picked,
    close: () => {
      settle(null);
      shown.setVisible(false);
      shown.dispose();
    },
  };
}
