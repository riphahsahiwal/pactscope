"use client";

import dynamic from "next/dynamic";
import { useEffect, useState } from "react";

// react-pdf must load client-side only (A2 correction: next/dynamic
// with ssr: false lives in this client-component wrapper, never in a
// Server Component). The worker is served locally from
// public/pdf.worker.min.mjs — never a CDN (A2).
const Document = dynamic(
  async () => {
    const mod = await import("react-pdf");
    const { pdfjs } = mod;
    pdfjs.GlobalWorkerOptions.workerSrc = "/pdf.worker.min.mjs";
    return mod.Document;
  },
  { ssr: false },
);
const Page = dynamic(async () => (await import("react-pdf")).Page, {
  ssr: false,
});

/**
 * PDF page renderer (doc 05 §7). The parent owns the bytes (fetched
 * from the authorized download endpoint as an object URL) and the
 * current page; this component only renders. A rendering failure
 * never blocks reading the extracted text — the parent always shows
 * the text fallback alongside.
 */
export function PdfViewer({
  fileUrl,
  pageNumber,
  numPages,
  onLoadSuccess,
  scale,
}: {
  fileUrl: string;
  pageNumber: number;
  numPages: number | null;
  onLoadSuccess: (numPages: number) => void;
  scale: number;
}) {
  const [renderError, setRenderError] = useState<string | null>(null);

  useEffect(() => {
    setRenderError(null);
  }, [fileUrl, pageNumber]);

  return (
    <div className="overflow-x-auto rounded-md border border-border bg-surface p-2">
      {renderError ? (
        <div role="alert" className="p-4 text-sm">
          <p className="font-medium text-priority-high">
            Could not render page {pageNumber} — the extracted text is still
            available below.
          </p>
          <p className="mt-1 text-xs text-muted-foreground">{renderError}</p>
        </div>
      ) : (
        <Document
          file={fileUrl}
          onLoadSuccess={({ numPages: n }: { numPages: number }) => onLoadSuccess(n)}
          onLoadError={(err: Error) => setRenderError(err.message)}
          // A2 correction: v11 defaults suspense={true} and a failed
          // load throws and crashes the React tree. suspense={false}
          // keeps the failure inside this component's error path.
          suspense={false}
          loading={
            <p className="p-4 text-sm text-muted-foreground" role="status">
              Loading document…
            </p>
          }
          error={
            <p role="alert" className="p-4 text-sm text-priority-high">
              Could not load this document. The extracted text is still
              available below.
            </p>
          }
        >
          <Page
            pageNumber={pageNumber}
            scale={scale}
            renderTextLayer
            renderAnnotationLayer={false}
            onLoadError={(err: Error) => setRenderError(err.message)}
            loading={
              <p className="p-4 text-sm text-muted-foreground" role="status">
                Loading page {pageNumber}…
              </p>
            }
          />
        </Document>
      )}
      {numPages ? (
        <p className="px-2 pb-2 text-center text-xs text-muted-foreground">
          Page {pageNumber} of {numPages}
        </p>
      ) : null}
    </div>
  );
}
