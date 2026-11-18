"use client";

import { useRef, useState, type DragEvent } from "react";
import { FileUp, Loader2, Upload, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  ApiError,
  MAX_UPLOAD_BYTES,
  uploadDocument,
  type UploadResult,
} from "@/lib/api";

export type DropzoneState =
  | { kind: "idle" }
  | { kind: "drag-over" }
  | { kind: "selected"; file: File }
  | {
      kind: "uploading";
      file: File;
      loaded: number;
      total: number;
    }
  | { kind: "accepted"; file: File; result: UploadResult }
  | { kind: "error"; message: string; action: string };

const ACCEPTED_EXTENSIONS = [".pdf", ".docx"];
const ACCEPTED_MIME = new Set([
  "application/pdf",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
]);

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** Client-side pre-checks (doc 05 §3). A courtesy only — the server
 * re-validates everything. Returns the error copy, or null when the
 * file passes. */
export function preCheckFile(file: File): string | null {
  const lower = file.name.toLowerCase();
  const extOk = ACCEPTED_EXTENSIONS.some((ext) => lower.endsWith(ext));
  if (!extOk || (file.type !== "" && !ACCEPTED_MIME.has(file.type))) {
    return "Only PDF and DOCX files are accepted.";
  }
  if (file.size > MAX_UPLOAD_BYTES) {
    return "This file is larger than the 10 MB limit.";
  }
  if (file.size === 0) {
    return "This file is empty.";
  }
  return null;
}

function errorCopy(err: unknown): { message: string; action: string } {
  if (err instanceof ApiError) {
    switch (err.code) {
      case "FILE_TOO_LARGE":
        return {
          message: "This file is larger than the 10 MB limit.",
          action: "Choose a smaller file.",
        };
      case "FILE_TYPE_NOT_ALLOWED":
        return {
          message: "Only PDF and DOCX files are accepted.",
          action: "Choose a PDF or DOCX file.",
        };
      case "ENCRYPTED_DOCUMENT":
        return {
          message: "This PDF is password-protected.",
          action: "Remove the password and upload again.",
        };
      case "RATE_LIMITED":
        return {
          message: "Too many uploads. You can upload up to 10 files per hour.",
          action: "Wait a little while and try again.",
        };
      case "ABORTED":
        return { message: "Upload cancelled.", action: "Choose a file to try again." };
      case "NETWORK_ERROR":
        return {
          message: "Could not reach the local API.",
          action: "Check the API is running on port 8001 and try again.",
        };
      default:
        return { message: err.message, action: "Try again." };
    }
  }
  return { message: "The upload failed.", action: "Try again." };
}

/**
 * Upload dropzone (doc 05 §3): drag-and-drop and a keyboard-operable
 * "Choose file" button, client pre-checks, an explicit Upload
 * confirm (dropping a file never starts the upload), progress with
 * Cancel, and the 202 acceptance shown before handover to the
 * progress component.
 */
export function UploadDropzone({
  token,
  contractId,
  onAccepted,
}: {
  token: string;
  contractId: string;
  onAccepted: (result: UploadResult) => void;
}) {
  const [state, setState] = useState<DropzoneState>({ kind: "idle" });
  const inputRef = useRef<HTMLInputElement>(null);
  const abortRef = useRef<AbortController | null>(null);

  function selectFile(file: File | undefined) {
    if (!file) return;
    const problem = preCheckFile(file);
    if (problem) {
      setState({
        kind: "error",
        message: problem,
        action: "Choose a different file.",
      });
      return;
    }
    setState({ kind: "selected", file });
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    if (state.kind === "uploading") return;
    selectFile(event.dataTransfer.files?.[0]);
  }

  async function startUpload(file: File) {
    const controller = new AbortController();
    abortRef.current = controller;
    setState({ kind: "uploading", file, loaded: 0, total: file.size });
    try {
      const result = await uploadDocument(
        token,
        contractId,
        file,
        (progress) =>
          setState({ kind: "uploading", file, loaded: progress.loaded, total: progress.total }),
        controller.signal,
      );
      setState({ kind: "accepted", file, result });
      onAccepted(result);
    } catch (err) {
      if (err instanceof ApiError && err.code === "ABORTED") {
        setState({ kind: "idle" });
        return;
      }
      setState({ kind: "error", ...errorCopy(err) });
    } finally {
      abortRef.current = null;
    }
  }

  const percent =
    state.kind === "uploading" && state.total > 0
      ? Math.round((state.loaded / state.total) * 100)
      : 0;

  return (
    <div
      className="rounded-lg border border-border bg-surface p-4"
      aria-live="polite"
    >
      <div
        onDragOver={(event) => {
          event.preventDefault();
          if (state.kind === "idle" || state.kind === "error") {
            setState({ kind: "drag-over" });
          }
        }}
        onDragLeave={() => {
          if (state.kind === "drag-over") setState({ kind: "idle" });
        }}
        onDrop={onDrop}
        className={`rounded-md border-2 border-dashed px-4 py-8 text-center ${
          state.kind === "drag-over"
            ? "border-primary bg-surface-raised"
            : "border-border"
        }`}
      >
        <FileUp className="mx-auto size-6 text-muted-foreground" aria-hidden />
        <p className="mt-2 text-sm font-medium">
          {state.kind === "drag-over"
            ? "Drop the file to upload it."
            : "Upload a contract — PDF or DOCX, up to 10 MB and 100 pages."}
        </p>
        <p className="mt-1 text-xs text-muted-foreground">
          Dropping a file selects it; nothing uploads until you confirm.
        </p>
        <input
          ref={inputRef}
          type="file"
          accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
          className="sr-only"
          aria-label="Choose a contract file"
          onChange={(event) => {
            selectFile(event.target.files?.[0]);
            event.target.value = "";
          }}
          disabled={state.kind === "uploading"}
        />
        <Button
          type="button"
          variant="secondary"
          className="mt-4"
          disabled={state.kind === "uploading"}
          onClick={() => inputRef.current?.click()}
        >
          Choose file
        </Button>
      </div>

      {state.kind === "selected" ? (
        <div className="mt-4 rounded-md border border-border bg-surface-raised p-3">
          <p className="text-sm font-medium">{state.file.name}</p>
          <p className="mt-1 text-xs text-muted-foreground">
            {formatBytes(state.file.size)} ·{" "}
            {state.file.name.toLowerCase().endsWith(".pdf") ? "PDF" : "DOCX"}
          </p>
          <div className="mt-3 flex gap-2">
            <Button type="button" onClick={() => startUpload(state.file)}>
              <Upload aria-hidden /> Upload
            </Button>
            <Button
              type="button"
              variant="secondary"
              onClick={() => setState({ kind: "idle" })}
            >
              <X aria-hidden /> Remove
            </Button>
          </div>
        </div>
      ) : null}

      {state.kind === "uploading" ? (
        <div className="mt-4">
          <div className="flex items-center justify-between text-sm">
            <span className="font-medium">{state.file.name}</span>
            <span className="text-muted-foreground" aria-live="polite">
              {percent}% · {formatBytes(state.loaded)} of {formatBytes(state.total)}
            </span>
          </div>
          <div
            role="progressbar"
            aria-valuenow={percent}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-label="Upload progress"
            className="mt-2 h-2 overflow-hidden rounded-full bg-surface-raised"
          >
            <div
              className="h-full bg-primary transition-[width]"
              style={{ width: `${percent}%` }}
            />
          </div>
          <Button
            type="button"
            variant="secondary"
            className="mt-3"
            onClick={() => abortRef.current?.abort()}
          >
            <Loader2 className="animate-spin" aria-hidden /> Cancel upload
          </Button>
        </div>
      ) : null}

      {state.kind === "accepted" ? (
        <div className="mt-4 rounded-md border border-border bg-surface-raised p-3">
          <p className="text-sm font-medium">
            {state.result.duplicate
              ? "This file was already uploaded."
              : "Upload accepted."}
          </p>
          <p className="mt-1 text-xs text-muted-foreground">
            SHA-256 {state.result.sha256.slice(0, 12)}… · Version{" "}
            {state.result.document_version_id.slice(0, 8)}
          </p>
        </div>
      ) : null}

      {state.kind === "error" ? (
        <div role="alert" className="mt-4 rounded-md border border-priority-high p-3">
          <p className="text-sm font-medium text-priority-high">{state.message}</p>
          <p className="mt-1 text-xs text-muted-foreground">{state.action}</p>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            className="mt-3"
            onClick={() => setState({ kind: "idle" })}
          >
            Choose a different file
          </Button>
        </div>
      ) : null}
    </div>
  );
}
