export const GAPI_SCRIPT = "https://apis.google.com/js/api.js";
export const GIS_SCRIPT = "https://accounts.google.com/gsi/client";
const SCRIPT_REFERRER: ReferrerPolicy = "strict-origin-when-cross-origin";
const LOAD_MS = 20_000;

export class GoogleScriptError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "GoogleScriptError";
  }
}

export interface TokenResponse {
  access_token?: string;
  error?: string;
}

export interface TokenClientConfig {
  client_id: string;
  scope: string;
  include_granted_scopes: boolean;
  callback: (response: TokenResponse) => void;
  error_callback: (error: { type: string }) => void;
}

export interface DocsView {
  setIncludeFolders(included: boolean): DocsView;
  setSelectFolderEnabled(enabled: boolean): DocsView;
  setEnableDrives(enabled: boolean): DocsView;
  setOwnedByMe(owned: boolean): DocsView;
  setParent(parentId: string): DocsView;
  setLabel(label: string): DocsView;
  setMode(mode: string): DocsView;
}

export type PickerResponse = Record<string, unknown>;

export interface ShownPicker {
  setVisible(visible: boolean): void;
  dispose(): void;
}

export interface PickerBuilder {
  addView(view: DocsView): PickerBuilder;
  enableFeature(feature: string): PickerBuilder;
  setAppId(appId: string): PickerBuilder;
  setDeveloperKey(key: string): PickerBuilder;
  setOAuthToken(token: string): PickerBuilder;
  setOrigin(origin: string): PickerBuilder;
  setTitle(title: string): PickerBuilder;
  setSelectableMimeTypes(mimeTypes: string): PickerBuilder;
  setCallback(callback: (response: PickerResponse) => void): PickerBuilder;
  build(): ShownPicker;
}

export interface PickerNamespace {
  Action: { PICKED: string; CANCEL: string; ERROR: string };
  Response: { ACTION: string; DOCUMENTS: string };
  Document: { ID: string; NAME: string; MIME_TYPE: string };
  Feature: { MULTISELECT_ENABLED: string };
  ViewId: { DOCS: string };
  DocsViewMode: { LIST: string };
  DocsView: new (viewId: string) => DocsView;
  PickerBuilder: new () => PickerBuilder;
}

export interface GoogleNamespace {
  accounts: {
    oauth2: {
      initTokenClient(config: TokenClientConfig): { requestAccessToken(): void };
      hasGrantedAllScopes(response: TokenResponse, scope: string): boolean;
    };
  };
  picker: PickerNamespace;
}

interface GapiLoadConfig {
  callback: () => void;
  onerror: () => void;
  timeout: number;
  ontimeout: () => void;
}

interface GoogleWindow {
  gapi?: { load(library: string, config: GapiLoadConfig): void };
  google?: Partial<GoogleNamespace>;
}

function googleWindow(): GoogleWindow {
  return window as unknown as GoogleWindow;
}

function loadScript(src: string): Promise<void> {
  return new Promise((resolve, reject) => {
    const script = document.createElement("script");
    const settle = (failure: string | null) => {
      clearTimeout(timer);
      script.onload = null;
      script.onerror = null;
      if (failure === null) {
        resolve();
        return;
      }
      script.remove();
      reject(new GoogleScriptError(`${src} ${failure}`));
    };
    const timer = setTimeout(() => settle("timed out"), LOAD_MS);
    script.src = src;
    script.async = true;
    script.referrerPolicy = SCRIPT_REFERRER;
    script.onload = () => settle(null);
    script.onerror = () => settle("did not load");
    document.head.append(script);
  });
}

function loadPicker(): Promise<void> {
  const { gapi } = googleWindow();
  if (!gapi) return Promise.reject(new GoogleScriptError(`${GAPI_SCRIPT} loaded without gapi`));
  return new Promise((resolve, reject) => {
    const failed = () => reject(new GoogleScriptError("The Google Picker did not load"));
    gapi.load("picker", { callback: resolve, onerror: failed, timeout: LOAD_MS, ontimeout: failed });
  });
}

function isLoaded(google: Partial<GoogleNamespace> | undefined): google is GoogleNamespace {
  return Boolean(google?.accounts?.oauth2 && google.picker);
}

export async function loadGoogle(): Promise<GoogleNamespace> {
  const loaded = googleWindow();
  await Promise.all([loaded.gapi ? null : loadScript(GAPI_SCRIPT), loaded.google?.accounts?.oauth2 ? null : loadScript(GIS_SCRIPT)]);
  if (!googleWindow().google?.picker) await loadPicker();
  const google = googleWindow().google;
  if (!isLoaded(google)) throw new GoogleScriptError("Google sign-in and the Picker did not load");
  return google;
}
