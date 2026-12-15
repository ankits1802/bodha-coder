import { NOTE_TYPES } from "@/lib/noteFiles";
import type { DocsView, GoogleNamespace, PickerNamespace, PickerResponse, TokenResponse } from "./googleScripts";

export const DRIVE_FILE_SCOPE = "https://www.googleapis.com/auth/drive.file";
export const FOLDER_TYPE = "application/vnd.google-apps.folder";
const POPUP_CLOSED = "popup_closed";
const SIZE_FIELD = "sizeBytes";
const DIGITS = /^\d+$/;

export interface PickerSettings {
  client_id: string;
  api_key: string;
  app_id: string;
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

function notesView(picker: PickerNamespace, sharedDrives: boolean): DocsView {
  const view = new picker.DocsView(picker.ViewId.DOCS)
    .setIncludeFolders(true)
    .setSelectFolderEnabled(false)
    .setMimeTypes([...NOTE_TYPES, FOLDER_TYPE].join(","))
    .setMode(picker.DocsViewMode.LIST);
  return sharedDrives ? view.setEnableDrives(true) : view;
}

export function openPicker(google: GoogleNamespace, settings: PickerSettings, token: string): OpenPicker {
  const { picker } = google;
  let settle: (items: DriveItem[] | null) => void = () => undefined;
  let fail: (error: unknown) => void = () => undefined;
  const picked = new Promise<DriveItem[] | null>((resolve, reject) => {
    settle = resolve;
    fail = reject;
  });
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
  const shown = new picker.PickerBuilder()
    .setAppId(settings.app_id)
    .setDeveloperKey(settings.api_key)
    .setOAuthToken(token)
    .setOrigin(window.location.origin)
    .enableFeature(picker.Feature.MULTISELECT_ENABLED)
    .addView(notesView(picker, false))
    .addView(notesView(picker, true))
    .setCallback(answer)
    .build();
  shown.setVisible(true);
  return {
    picked,
    close: () => {
      settle(null);
      shown.setVisible(false);
      shown.dispose();
    },
  };
}
