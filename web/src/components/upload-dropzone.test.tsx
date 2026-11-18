import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { UploadDropzone, formatBytes, preCheckFile } from "./upload-dropzone";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    uploadDocument: vi.fn(),
  };
});

import { uploadDocument } from "@/lib/api";

const mockedUpload = vi.mocked(uploadDocument);

function pdfFile(name = "contract.pdf", size = 1024): File {
  const bytes = new Uint8Array(size);
  return new File([bytes], name, { type: "application/pdf" });
}

describe("preCheckFile", () => {
  it("accepts a small PDF", () => {
    expect(preCheckFile(pdfFile())).toBeNull();
  });

  it("rejects an oversized file", () => {
    expect(preCheckFile(pdfFile("big.pdf", 10 * 1024 * 1024 + 1))).toMatch(
      /larger than the 10 MB limit/,
    );
  });

  it("rejects a wrong extension", () => {
    const file = new File([new Uint8Array(10)], "notes.txt", {
      type: "text/plain",
    });
    expect(preCheckFile(file)).toMatch(/Only PDF and DOCX/);
  });

  it("rejects an empty file", () => {
    expect(preCheckFile(pdfFile("empty.pdf", 0))).toMatch(/empty/);
  });
});

describe("formatBytes", () => {
  it("formats bytes, KB and MB", () => {
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(2048)).toBe("2.0 KB");
    expect(formatBytes(5 * 1024 * 1024)).toBe("5.0 MB");
  });
});

describe("UploadDropzone", () => {
  it("renders the idle copy and a keyboard-operable Choose file button", () => {
    render(
      <UploadDropzone token="t" contractId="c" onAccepted={() => {}} />,
    );
    expect(
      screen.getByText(/Upload a contract — PDF or DOCX, up to 10 MB/),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Choose file" }),
    ).toBeInTheDocument();
  });

  it("shows an inline error for an oversized file and never uploads", async () => {
    const user = userEvent.setup();
    render(
      <UploadDropzone token="t" contractId="c" onAccepted={() => {}} />,
    );
    const input = screen.getByLabelText("Choose a contract file");
    await user.upload(input, pdfFile("big.pdf", 11 * 1024 * 1024));
    expect(
      screen.getByRole("alert"),
    ).toHaveTextContent(/larger than the 10 MB limit/);
    expect(mockedUpload).not.toHaveBeenCalled();
  });

  it("selects a valid file and uploads on explicit confirm", async () => {
    const user = userEvent.setup();
    mockedUpload.mockResolvedValue({
      document_version_id: "v1",
      status: "queued",
      sha256: "a".repeat(64),
      duplicate: false,
      message: "Document accepted for processing.",
    });
    const onAccepted = vi.fn();
    render(
      <UploadDropzone token="t" contractId="c" onAccepted={onAccepted} />,
    );
    const input = screen.getByLabelText("Choose a contract file");
    await user.upload(input, pdfFile());
    // Dropping/selecting alone does not start the upload.
    expect(mockedUpload).not.toHaveBeenCalled();
    expect(screen.getByText("contract.pdf")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Upload/ }));
    expect(mockedUpload).toHaveBeenCalledTimes(1);
    expect(await screen.findByText("Upload accepted.")).toBeInTheDocument();
    expect(onAccepted).toHaveBeenCalledWith(
      expect.objectContaining({ document_version_id: "v1" }),
    );
  });

  it("shows the API rejection in plain language", async () => {
    const user = userEvent.setup();
    const { ApiError } = await import("@/lib/api");
    mockedUpload.mockRejectedValue(
      new ApiError(422, "ENCRYPTED_DOCUMENT", "This PDF is password-protected."),
    );
    render(
      <UploadDropzone token="t" contractId="c" onAccepted={() => {}} />,
    );
    const input = screen.getByLabelText("Choose a contract file");
    await user.upload(input, pdfFile());
    await user.click(screen.getByRole("button", { name: /Upload/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      /password-protected/,
    );
  });
});
