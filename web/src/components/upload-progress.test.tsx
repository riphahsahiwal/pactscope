import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { UploadProgress } from "./upload-progress";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    getVersion: vi.fn(),
    retryExtraction: vi.fn(),
  };
});

import { getVersion, retryExtraction, type DocumentVersion } from "@/lib/api";

const mockedGetVersion = vi.mocked(getVersion);
const mockedRetry = vi.mocked(retryExtraction);

function version(overrides: Partial<DocumentVersion> = {}): DocumentVersion {
  return {
    id: "v1",
    contract_id: "c1",
    version_number: 1,
    original_filename: "contract.pdf",
    mime_type: "application/pdf",
    file_size_bytes: 1234,
    sha256: "a".repeat(64),
    page_count: 2,
    extraction_status: "queued",
    extraction_metadata: {},
    created_at: "2026-11-18T00:00:00Z",
    ...overrides,
  };
}

describe("UploadProgress", () => {
  it("polls until ready, then offers Open document", async () => {
    mockedGetVersion
      .mockResolvedValueOnce(version({ extraction_status: "queued" }))
      .mockResolvedValueOnce(
        version({ extraction_status: "ready", page_count: 2 }),
      );
    render(
      <UploadProgress token="t" versionId="v1" contractId="c1" />,
    );
    // The second poll lands after the 2 s interval; allow 5 s.
    expect(
      await screen.findByText(
        /Extraction complete — 2 pages ready/,
        {},
        { timeout: 5000 },
      ),
    ).toBeInTheDocument();
    const link = screen.getByRole("link", { name: "Open document" });
    expect(link).toHaveAttribute("href", "/contracts/c1/documents/v1");
  });

  it("shows the failure reason and a Retry button", async () => {
    mockedGetVersion.mockResolvedValue(
      version({
        extraction_status: "failed",
        extraction_metadata: { error_code: "EXTRACTION_TIMEOUT" },
      }),
    );
    mockedRetry.mockResolvedValue(
      version({ extraction_status: "queued", extraction_metadata: {} }),
    );
    render(
      <UploadProgress token="t" versionId="v1" contractId="c1" />,
    );
    expect(await screen.findByRole("alert")).toHaveTextContent(
      /longer than the 60-second limit/,
    );
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Retry extraction" }));
    await waitFor(() => expect(mockedRetry).toHaveBeenCalledWith("t", "v1"));
  });

  it("shows the partial warning with the warned-page count", async () => {
    mockedGetVersion.mockResolvedValue(
      version({
        extraction_status: "partial",
        page_count: 4,
        extraction_metadata: { warnings: { SHORT_PAGE: 1, NEEDS_OCR: 1 } },
      }),
    );
    render(
      <UploadProgress token="t" versionId="v1" contractId="c1" />,
    );
    expect(await screen.findByText(/finished with warnings — 2 of 4 pages/)).toBeInTheDocument();
  });
});
