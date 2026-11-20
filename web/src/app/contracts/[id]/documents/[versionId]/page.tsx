"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";

import { AppHeader } from "@/components/app-header";
import {
  CandidatesPanel,
} from "@/components/candidates-panel";
import {
  ClausePanel,
  pageStartOffsets,
  splitTextForClause,
} from "@/components/clause-panel";
import { PdfViewer } from "@/components/pdf-viewer";
import { SegmentAction } from "@/components/segment-action";
import { SegmentationQualityWarning } from "@/components/segmentation-quality-warning";
import { Button } from "@/components/ui/button";
import {
  ApiError,
  downloadDocument,
  getVersion,
  listPages,
  type Clause,
  type DocumentPage,
  type DocumentVersion,
} from "@/lib/api";

type LoadState =
  | { kind: "no-token" }
  | { kind: "loading" }
  | { kind: "not-found" }
  | { kind: "error"; message: string }
  | {
      kind: "ready";
      version: DocumentVersion;
      pages: DocumentPage[];
    };

const QUALITY_LABELS: Record<string, string> = {
  good: "Good",
  partial: "Partial",
  empty: "Empty",
  needs_ocr: "Needs OCR",
  failed: "Failed",
};

/**
 * Document viewer (doc 05 §7): PDF rendered page by page with a
 * pages-and-text panel; DOCX as one flowing-text view. The extracted
 * text is always available — a rendering failure never blocks reading.
 * Two panes at ≥1024 px, tabs below.
 */
export default function DocumentViewerPage({
  params,
}: {
  params: Promise<{ id: string; versionId: string }>;
}) {
  const [ids, setIds] = useState<{ id: string; versionId: string } | null>(null);
  const [state, setState] = useState<LoadState>({ kind: "loading" });
  const [pageNumber, setPageNumber] = useState(1);
  const [numPages, setNumPages] = useState<number | null>(null);
  const [fileUrl, setFileUrl] = useState<string | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [scale, setScale] = useState(1);
  const [tab, setTab] = useState<"document" | "pages">("document");
  const [downloading, setDownloading] = useState(false);
  const [token, setToken] = useState<string | null>(null);
  const [activeClause, setActiveClause] = useState<Clause | null>(null);
  // Bumped on every successful segmentation: the clause panel
  // remounts (new key) and refetches, because re-segmentation
  // replaces every clause ID — the old list is never patched.
  const [segmentationRefresh, setSegmentationRefresh] = useState(0);

  useEffect(() => {
    void params.then(setIds);
  }, [params]);

  useEffect(() => {
    if (!ids) return;
    const token = sessionStorage.getItem("pactscope_token");
    if (!token) {
      setState({ kind: "no-token" });
      return;
    }
    setToken(token);
    Promise.all([
      getVersion(token, ids.versionId),
      listPages(token, ids.versionId, 100, 0),
    ])
      .then(([version, pages]) =>
        setState({ kind: "ready", version, pages: pages.items }),
      )
      .catch((err: unknown) => {
        if (err instanceof ApiError && err.status === 401) {
          sessionStorage.removeItem("pactscope_token");
          setState({ kind: "no-token" });
        } else if (err instanceof ApiError && err.status === 404) {
          setState({ kind: "not-found" });
        } else if (err instanceof ApiError) {
          setState({ kind: "error", message: err.message });
        } else {
          setState({ kind: "error", message: "Could not reach the local API." });
        }
      });
  }, [ids]);

  const version = state.kind === "ready" ? state.version : null;
  const pages = useMemo(
    () => (state.kind === "ready" ? state.pages : []),
    [state],
  );
  const isPdf = version?.mime_type === "application/pdf";
  const isDocx =
    version?.mime_type ===
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
  const totalPages = numPages ?? version?.page_count ?? pages.length;
  const selectedPage = pages.find((p) => p.page_number === pageNumber) ?? pages[0];
  const allNeedsOcr =
    pages.length > 0 && pages.every((p) => p.extraction_quality === "needs_ocr");
  const warnedPages = pages.filter((p) => p.extraction_quality !== "good");

  // Fetch the original bytes for the PDF renderer (authorized
  // download endpoint; the bytes never leave this page's memory).
  useEffect(() => {
    if (!version || !isPdf || !ids) return;
    const token = sessionStorage.getItem("pactscope_token");
    if (!token) return;
    let revoked = false;
    let url: string | null = null;
    downloadDocument(token, version.id)
      .then(({ blob }) => {
        if (revoked) return;
        url = URL.createObjectURL(blob);
        setFileUrl(url);
      })
      .catch(() =>
        setFileError("Could not load the original file for rendering."),
      );
    return () => {
      revoked = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [version, isPdf, ids]);

  const goToPage = useCallback(
    (n: number) => {
      if (!totalPages) return;
      setPageNumber(Math.min(Math.max(1, n), totalPages));
    },
    [totalPages],
  );

  // Clause navigation: move the PDF viewer to the clause's first
  // page (DOCX has no pages — the flowing text is the target) and
  // mark the clause active so its exact span is highlighted in the
  // extracted text and shown in the panel.
  const onSelectClause = useCallback(
    (clause: Clause) => {
      setActiveClause(clause);
      if (isPdf) goToPage(clause.start_page);
    },
    [goToPage, isPdf],
  );

  const onShowClauseInText = useCallback(() => {
    if (window.innerWidth < 1024) setTab("pages");
    document
      .getElementById("clause-source-text")
      ?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, []);

  // Offsets of each page in the joined page text, for the exact-span
  // highlight (docs/m2/01 §1: pages joined with a single "\n").
  const starts = useMemo(() => pageStartOffsets(pages), [pages]);

  // Arrow-key page navigation listens on the window: after the
  // "Open document" navigation, focus sits on <body>, so a handler
  // on the page div would never see the key (the event target is
  // outside the div). Typing in the page-number input is excluded.
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      const target = event.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT")
      ) {
        return;
      }
      if (event.key === "ArrowLeft") {
        event.preventDefault();
        setPageNumber((n) => Math.max(1, n - 1));
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        setPageNumber((n) => Math.min(totalPages || 1, n + 1));
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [totalPages]);

  async function onDownload() {
    if (!version || !ids) return;
    const token = sessionStorage.getItem("pactscope_token");
    if (!token) return;
    setDownloading(true);
    try {
      const { blob, filename } = await downloadDocument(token, version.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } finally {
      setDownloading(false);
    }
  }

  return (
    <div className="min-h-screen bg-background">
      <AppHeader />
      <main className="mx-auto max-w-7xl px-4 py-8">
        {state.kind === "loading" ? (
          <p className="text-sm text-muted-foreground" role="status">
            Loading document…
          </p>
        ) : null}

        {state.kind === "no-token" ? (
          <div className="rounded-lg border border-border bg-surface p-6">
            <h1 className="text-lg font-semibold">Sign in required</h1>
            <Link
              href="/sign-in"
              className="mt-4 inline-flex h-9 items-center rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground hover:opacity-90"
            >
              Go to sign-in
            </Link>
          </div>
        ) : null}

        {state.kind === "not-found" ? (
          <div className="rounded-lg border border-border bg-surface p-6">
            <h1 className="text-lg font-semibold">Document not found</h1>
            <p className="mt-1 text-sm text-muted-foreground">
              This document does not exist, or you do not have access to it.
            </p>
            {ids ? (
              <Link
                href={`/contracts/${ids.id}`}
                className="mt-4 inline-flex h-9 items-center rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground hover:opacity-90"
              >
                Back to contract
              </Link>
            ) : null}
          </div>
        ) : null}

        {state.kind === "error" ? (
          <div role="alert" className="rounded-lg border border-priority-high p-6">
            <p className="text-sm font-medium text-priority-high">{state.message}</p>
          </div>
        ) : null}

        {state.kind === "ready" && version && ids ? (
          <div>
            <div className="flex flex-wrap items-baseline justify-between gap-4">
              <div>
                <h1 className="text-2xl font-semibold">
                  {version.original_filename ?? "Document"}
                </h1>
                <p className="mt-1 text-sm text-muted-foreground">
                  Version {version.version_number} ·{" "}
                  {version.extraction_status ?? "unknown"} ·{" "}
                  {version.page_count ?? pages.length}{" "}
                  {(version.page_count ?? pages.length) === 1 ? "page" : "pages"}
                </p>
              </div>
              <div className="flex gap-2">
                <Button
                  type="button"
                  variant="secondary"
                  disabled={downloading}
                  onClick={() => void onDownload()}
                >
                  {downloading ? "Downloading…" : "Download original"}
                </Button>
                <Link
                  href={`/contracts/${ids.id}`}
                  className="inline-flex h-9 items-center rounded-md border border-border bg-surface px-4 text-sm font-medium hover:bg-surface-raised"
                >
                  Back to contract
                </Link>
              </div>
            </div>

            {version.extraction_status === "failed" ? (
              <div role="alert" className="mt-6 rounded-lg border border-priority-high p-4">
                <p className="text-sm font-medium text-priority-high">
                  Extraction failed for this version. The document cannot be
                  viewed — retry extraction from the contract page.
                </p>
              </div>
            ) : null}

            {version.extraction_status === "partial" ? (
              <div className="mt-6 rounded-lg border border-priority-medium bg-surface p-4">
                <p className="text-sm font-medium">
                  Extraction finished with warnings. Some pages have limited
                  or no text. The document is viewable, but a full review
                  needs the missing pages.
                </p>
                {warnedPages.length > 0 ? (
                  <p className="mt-1 text-xs text-muted-foreground">
                    Pages with warnings:{" "}
                    {warnedPages.map((p) => p.page_number).join(", ")}
                  </p>
                ) : null}
              </div>
            ) : null}

            {allNeedsOcr ? (
              <div className="mt-6 rounded-lg border border-border bg-surface p-4">
                <p className="text-sm">
                  This document appears to be scanned. Text extraction found
                  no readable text, and OCR is not part of this release.
                </p>
              </div>
            ) : null}

            {version.extraction_status !== "failed" ? (
              <div>
                {/* Tabs under 1024 px; two panes at ≥1024 px. */}
                <div
                  role="tablist"
                  aria-label="Viewer panels"
                  className="mt-6 flex gap-2 lg:hidden"
                >
                  <button
                    type="button"
                    role="tab"
                    aria-selected={tab === "document"}
                    onClick={() => setTab("document")}
                    className={`h-9 rounded-md px-4 text-sm font-medium ${
                      tab === "document"
                        ? "bg-primary text-primary-foreground"
                        : "border border-border bg-surface"
                    }`}
                  >
                    Document
                  </button>
                  <button
                    type="button"
                    role="tab"
                    aria-selected={tab === "pages"}
                    onClick={() => setTab("pages")}
                    className={`h-9 rounded-md px-4 text-sm font-medium ${
                      tab === "pages"
                        ? "bg-primary text-primary-foreground"
                        : "border border-border bg-surface"
                    }`}
                  >
                    Pages &amp; text
                  </button>
                </div>

                {/* 11fr/9fr ≈ the specified 55%/45% split; fr units
                    absorb the grid gap, unlike percentage columns. */}
                <div className="mt-4 grid gap-6 lg:grid-cols-[11fr_9fr]">
                  <section
                    aria-label="Document"
                    className={`min-w-0 ${tab === "pages" ? "hidden lg:block" : ""}`}
                  >
                    {isPdf ? (
                      <div>
                        {fileError ? (
                          <p role="alert" className="text-sm text-priority-high">
                            {fileError}
                          </p>
                        ) : fileUrl ? (
                          <PdfViewer
                            fileUrl={fileUrl}
                            pageNumber={pageNumber}
                            numPages={numPages}
                            onLoadSuccess={(n) => setNumPages(n)}
                            scale={scale}
                          />
                        ) : (
                          <p
                            className="rounded-md border border-border bg-surface p-4 text-sm text-muted-foreground"
                            role="status"
                          >
                            Loading document…
                          </p>
                        )}
                        <div className="mt-3 flex flex-wrap items-center gap-2">
                          <Button
                            type="button"
                            variant="secondary"
                            size="sm"
                            disabled={pageNumber <= 1}
                            onClick={() => goToPage(pageNumber - 1)}
                          >
                            Previous
                          </Button>
                          <label className="flex items-center gap-1 text-sm">
                            Page
                            <input
                              type="number"
                              min={1}
                              max={totalPages || 1}
                              value={pageNumber}
                              onChange={(e) =>
                                goToPage(Number(e.target.value) || 1)
                              }
                              className="w-16 rounded-md border border-border bg-surface px-2 py-1 text-sm"
                              aria-label={`Page number, of ${totalPages || 1}`}
                            />
                            of {totalPages || "…"}
                          </label>
                          <Button
                            type="button"
                            variant="secondary"
                            size="sm"
                            disabled={!totalPages || pageNumber >= totalPages}
                            onClick={() => goToPage(pageNumber + 1)}
                          >
                            Next
                          </Button>
                          <span className="ml-auto flex gap-1">
                            <Button
                              type="button"
                              variant="secondary"
                              size="sm"
                              aria-label="Zoom out"
                              onClick={() => setScale((s) => Math.max(0.5, s - 0.25))}
                            >
                              −
                            </Button>
                            <Button
                              type="button"
                              variant="secondary"
                              size="sm"
                              onClick={() => setScale(1)}
                            >
                              Fit width
                            </Button>
                            <Button
                              type="button"
                              variant="secondary"
                              size="sm"
                              aria-label="Zoom in"
                              onClick={() => setScale((s) => Math.min(3, s + 0.25))}
                            >
                              +
                            </Button>
                          </span>
                        </div>
                        <p className="mt-2 text-xs text-muted-foreground">
                          Use the left and right arrow keys to change pages.
                        </p>
                      </div>
                    ) : isDocx ? (
                      <div className="rounded-md border border-border bg-surface p-4">
                        <p className="text-sm font-medium">Text view</p>
                        <p className="mt-1 text-xs text-muted-foreground">
                          DOCX files have no pages, so the text is shown as
                          one flowing document. The original DOCX layout is
                          not rendered in M1.
                        </p>
                        <div className="mt-4 whitespace-pre-wrap text-sm leading-relaxed">
                          {selectedPage?.text_content ? (
                            activeClause ? (
                              splitTextForClause(
                                selectedPage.text_content,
                                starts.get(selectedPage.page_number) ?? 0,
                                activeClause,
                              ).map((seg, i) =>
                                seg.highlighted ? (
                                  <mark
                                    key={i}
                                    className="bg-highlight-evidence"
                                  >
                                    {seg.text}
                                  </mark>
                                ) : (
                                  <span key={i}>{seg.text}</span>
                                ),
                              )
                            ) : (
                              selectedPage.text_content
                            )
                          ) : (
                            "No text was extracted from this document."
                          )}
                        </div>
                      </div>
                    ) : (
                      <p className="text-sm text-muted-foreground">
                        This document type has no viewer in M1.
                      </p>
                    )}
                  </section>

                  <section
                    aria-label="Pages and text"
                    className={`min-w-0 ${tab === "document" ? "hidden lg:block" : ""}`}
                  >
                    <h2 className="text-lg font-semibold">Pages &amp; text</h2>
                    {pages.length === 0 ? (
                      <p className="mt-3 text-sm text-muted-foreground">
                        No pages were extracted.
                      </p>
                    ) : (
                      <ul className="mt-3 space-y-2">
                        {pages.map((p) => (
                          <li key={p.page_number}>
                            <button
                              type="button"
                              onClick={() => {
                                setPageNumber(p.page_number);
                                setTab("document");
                              }}
                              aria-current={p.page_number === pageNumber}
                              className={`flex w-full items-center justify-between gap-2 rounded-md border px-3 py-2 text-left text-sm ${
                                p.page_number === pageNumber
                                  ? "border-primary bg-surface-raised"
                                  : "border-border bg-surface"
                              }`}
                            >
                              <span>Page {p.page_number}</span>
                              <span className="text-xs text-muted-foreground">
                                {QUALITY_LABELS[p.extraction_quality ?? ""] ??
                                  p.extraction_quality ??
                                  "—"}{" "}
                                · {(p.text_content ?? "").length} chars
                              </span>
                            </button>
                          </li>
                        ))}
                      </ul>
                    )}
                    {selectedPage ? (
                      <div className="mt-6" id="clause-source-text">
                        <h3 className="text-sm font-semibold">
                          Page {selectedPage.page_number} —{" "}
                          {QUALITY_LABELS[selectedPage.extraction_quality ?? ""] ??
                            selectedPage.extraction_quality ??
                            "—"}
                        </h3>
                        <pre className="mt-2 overflow-auto whitespace-pre-wrap rounded-md border border-border bg-surface p-3 font-mono text-xs leading-relaxed">
                          {selectedPage.text_content ? (
                            activeClause ? (
                              splitTextForClause(
                                selectedPage.text_content,
                                starts.get(selectedPage.page_number) ?? 0,
                                activeClause,
                              ).map((seg, i) =>
                                seg.highlighted ? (
                                  <mark
                                    key={i}
                                    className="bg-highlight-evidence"
                                  >
                                    {seg.text}
                                  </mark>
                                ) : (
                                  <span key={i}>{seg.text}</span>
                                ),
                              )
                            ) : (
                              selectedPage.text_content
                            )
                          ) : (
                            "No text was extracted from this page."
                          )}
                        </pre>
                      </div>
                    ) : null}
                  </section>
                </div>
              </div>
            ) : null}

            {version.extraction_status !== "failed" && token ? (
              <div className="mt-10 space-y-8 border-t border-border pt-6">
                <SegmentAction
                  token={token}
                  versionId={version.id}
                  onSegmented={() => {
                    // The old clause IDs no longer exist after a
                    // re-segmentation, so drop the active clause
                    // as well as remounting the panel below.
                    setActiveClause(null);
                    setSegmentationRefresh((n) => n + 1);
                  }}
                />
                <SegmentationQualityWarning
                  key={`quality-${segmentationRefresh}`}
                  token={token}
                  versionId={version.id}
                />
                <ClausePanel
                  key={segmentationRefresh}
                  token={token}
                  versionId={version.id}
                  isDocx={isDocx}
                  pages={pages}
                  activeClauseId={activeClause?.id ?? null}
                  onSelectClause={onSelectClause}
                  onShowInText={onShowClauseInText}
                />
                <CandidatesPanel
                  key={`candidates-${segmentationRefresh}`}
                  token={token}
                  contractId={ids.id}
                  versionId={version.id}
                  isDocx={isDocx}
                />
              </div>
            ) : null}

            <p className="mt-10 text-xs text-muted-foreground">
              PactScope extracts and organises contract text. It does not
              provide legal advice.
            </p>
          </div>
        ) : null}
      </main>
    </div>
  );
}
