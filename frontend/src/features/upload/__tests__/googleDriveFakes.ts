import { vi } from "vitest";
import type { CodeClientConfig, CodeResponse, PickerResponse } from "@/lib/googleDrive/googleScripts";

export const TOKEN = "synthetic-drive-token";
export const CODE = "synthetic-drive-code";
export const DRIVE_FILE = "https://www.googleapis.com/auth/drive.file";
export const DRIVE_EMAIL = "dr.ak@example.com";
export const PICKER = { client_id: "1234-synthetic.apps.googleusercontent.com", api_key: "synthetic-picker-key", app_id: "123456789012" };
export const PDF = "application/pdf";
export const DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
export const GOOGLE_DOC = "application/vnd.google-apps.document";
export const FOLDER = "application/vnd.google-apps.folder";
export const MAX_FILE_MB = 50;

export type CodeAnswer = { response: CodeResponse } | { error: string };

export interface PickedDoc {
  id: string;
  name: string;
  mimeType: string;
  sizeBytes?: number | string;
}

export interface FakeView {
  calls: Record<string, unknown>;
}

export interface FakeBuilder {
  calls: Record<string, unknown>;
  features: string[];
  views: FakeView[];
  shown: boolean;
  disposed: boolean;
  answer(response: PickerResponse): void;
}

export interface FakeGoogle {
  codeConfigs: CodeClientConfig[];
  builders: FakeBuilder[];
  pickerLoads: number;
}

interface GoogleOptions {
  code?: CodeAnswer;
  picked: PickerResponse | null;
}

function fakePicker(google: FakeGoogle, scripted: PickerResponse | null) {
  class DocsView implements FakeView {
    calls: Record<string, unknown> = {};
    constructor(viewId: string) {
      this.calls.viewId = viewId;
    }
    setIncludeFolders = (value: boolean) => this.record("includeFolders", value);
    setSelectFolderEnabled = (value: boolean) => this.record("selectFolder", value);
    setEnableDrives = (value: boolean) => this.record("enableDrives", value);
    setOwnedByMe = (value: boolean) => this.record("ownedByMe", value);
    setParent = (value: string) => this.record("parent", value);
    setLabel = (value: string) => this.record("label", value);
    setMode = (value: string) => this.record("mode", value);
    private record(name: string, value: unknown): this {
      this.calls[name] = value;
      return this;
    }
  }
  class PickerBuilder implements FakeBuilder {
    calls: Record<string, unknown> = {};
    features: string[] = [];
    views: FakeView[] = [];
    shown = false;
    disposed = false;
    private callback: ((response: PickerResponse) => void) | null = null;
    constructor() {
      google.builders.push(this);
    }
    addView = (view: FakeView) => this.chain(() => this.views.push(view));
    enableFeature = (feature: string) => this.chain(() => this.features.push(feature));
    setAppId = (value: string) => this.chain(() => (this.calls.appId = value));
    setDeveloperKey = (value: string) => this.chain(() => (this.calls.developerKey = value));
    setOAuthToken = (value: string) => this.chain(() => (this.calls.token = value));
    setOrigin = (value: string) => this.chain(() => (this.calls.origin = value));
    setTitle = (value: string) => this.chain(() => (this.calls.title = value));
    setSelectableMimeTypes = (value: string) => this.chain(() => (this.calls.selectable = value));
    setCallback = (callback: (response: PickerResponse) => void) => this.chain(() => (this.callback = callback));
    answer = (response: PickerResponse) => this.callback?.(response);
    build = () => ({
      setVisible: (visible: boolean) => {
        this.shown = visible;
        if (!visible || scripted === null) return;
        queueMicrotask(() => {
          this.answer({ action: "loaded" });
          this.answer(scripted);
        });
      },
      dispose: () => {
        this.disposed = true;
      },
    });
    private chain(step: () => unknown): this {
      step();
      return this;
    }
  }
  return {
    Action: { PICKED: "picked", CANCEL: "cancel", ERROR: "error" },
    Response: { ACTION: "action", DOCUMENTS: "docs" },
    Document: { ID: "id", NAME: "name", MIME_TYPE: "mimeType" },
    Feature: { MULTISELECT_ENABLED: "multiselectEnabled" },
    ViewId: { DOCS: "all" },
    DocsViewMode: { LIST: "list" },
    DocsView,
    PickerBuilder,
  };
}

function answerCode(config: CodeClientConfig, answer: CodeAnswer): void {
  queueMicrotask(() => ("error" in answer ? config.error_callback({ type: answer.error }) : config.callback(answer.response)));
}

export function installGoogle({ code = { response: { code: CODE, scope: DRIVE_FILE } }, picked }: GoogleOptions): FakeGoogle {
  const google: FakeGoogle = { codeConfigs: [], builders: [], pickerLoads: 0 };
  const namespace: Record<string, unknown> = {
    accounts: {
      oauth2: {
        initCodeClient: (config: CodeClientConfig) => {
          google.codeConfigs.push(config);
          return { requestCode: () => answerCode(config, code) };
        },
      },
    },
  };
  const target = window as unknown as Record<string, unknown>;
  target.google = namespace;
  target.gapi = {
    load: vi.fn((library: string, config: { callback: () => void }) => {
      google.pickerLoads += 1;
      namespace.picker = fakePicker(google, picked);
      config.callback();
    }),
  };
  return google;
}

export function removeGoogle(): void {
  const target = window as unknown as Record<string, unknown>;
  delete target.google;
  delete target.gapi;
  document.head.querySelectorAll("script").forEach((script) => script.remove());
}

export function pickedDocs(...docs: PickedDoc[]): PickerResponse {
  return { action: "picked", docs };
}

export function bytes(text: string): Response {
  return new Response(new TextEncoder().encode(text), { status: 200 });
}

export function driveError(status: number, reason: string | null = null): Response {
  const body = reason === null ? "" : JSON.stringify({ error: { errors: [{ domain: "usageLimits", reason, message: reason }], code: status, message: reason } });
  return new Response(body, { status, headers: { "Content-Type": "application/json" } });
}

export function json(body: unknown): Response {
  return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
}
