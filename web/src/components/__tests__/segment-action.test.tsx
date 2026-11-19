import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SegmentAction, segmentErrorMessage } from "../segment-action";
import { ApiError } from "@/lib/api";

/**
 * Segment action tests (M3-A workstream E). The API module is NOT
 * mocked: the action's real `listAllClauses` + `segmentDocument`
 * run against a stubbed `fetch`, so the request count — the
 * double-submit guard — is asserted on real calls. No contract
 * text is used here; clause counts and versions are invented.
 */

const SEGMENT_URL_PART = "/segment";
const CLAUSES_URL_PART = "/clauses";

function jsonResponse(body: unknown, ok = true, status = 200) {
  return { ok, status, json: async () => body } as Response;
}

function segmentBody(count = 15, version = "m2c-rules-1") {
  return {
    document_version_id: "v1",
    clause_count: count,
    classifier_version: version,
  };
}

interface FetchStubOptions {
  /** Clause rows the GET list returns (determines confirm gating). */
  existingCount?: number;
  /** If set, the segment POST fails with this status + envelope. */
  segmentError?: { status: number; code: string; message: string };
  /** If set, the segment POST never resolves until released. */
  deferSegment?: { resolve: (v: unknown) => void; promise: Promise<unknown> };
}

/** Route fetch by method + URL, like the real API surface. */
function stubFetch(opts: FetchStubOptions = {}) {
  const calls: { method: string; url: string }[] = [];
  const mock = vi.fn((url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    calls.push({ method, url });
    if (url.includes(CLAUSES_URL_PART) && method === "GET") {
      const total = opts.existingCount ?? 0;
      const limit = Number(new URL(url).searchParams.get("limit") ?? "100");
      const offset = Number(new URL(url).searchParams.get("offset") ?? "0");
      const items = Array.from({ length: total }, (_, i) => ({ id: `c-${i}` }));
      return Promise.resolve(
        jsonResponse({ items: items.slice(offset, offset + limit), total }),
      );
    }
    if (url.includes(SEGMENT_URL_PART) && method === "POST") {
      if (opts.deferSegment) return opts.deferSegment.promise as Promise<Response>;
      if (opts.segmentError) {
        const e = opts.segmentError;
        return Promise.resolve(
          jsonResponse(
            { error: { code: e.code, message: e.message } },
            false,
            e.status,
          ),
        );
      }
      return Promise.resolve(jsonResponse(segmentBody()));
    }
    return Promise.resolve(jsonResponse({}));
  });
  return { mock, calls };
}

function renderAction(onSegmented = vi.fn()) {
  return {
    onSegmented,
    ...render(
      <SegmentAction token="t" versionId="v1" onSegmented={onSegmented} />,
    ),
  };
}

async function triggerButton() {
  return screen.findByRole("button", { name: "Segment clauses" });
}

beforeEach(() => {
  vi.clearAllMocks();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("SegmentAction", () => {
  it("segments directly with no confirm step when no clauses exist, and shows count + version", async () => {
    const { mock, calls } = stubFetch({ existingCount: 0 });
    vi.stubGlobal("fetch", mock);
    const user = userEvent.setup();
    const { onSegmented } = renderAction();
    const button = await triggerButton();
    await user.click(button);
    expect(
      await screen.findByText(/Segmented 15 clauses using m2c-rules-1/),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/The clause list below has been refreshed/),
    ).toBeInTheDocument();
    expect(onSegmented).toHaveBeenCalledTimes(1);
    expect(
      calls.filter((c) => c.method === "POST" && c.url.includes(SEGMENT_URL_PART)),
    ).toHaveLength(1);
    // No confirm dialog was ever shown.
    expect(
      screen.queryByRole("alertdialog"),
    ).not.toBeInTheDocument();
  });

  it("disables the button while processing and double-click issues exactly one request", async () => {
    let release!: (v: unknown) => void;
    const promise = new Promise<unknown>((resolve) => {
      release = resolve;
    });
    const { mock, calls } = stubFetch({
      existingCount: 0,
      deferSegment: { resolve: release, promise },
    });
    vi.stubGlobal("fetch", mock);
    const user = userEvent.setup();
    renderAction();
    const button = await triggerButton();
    await user.click(button);
    // Processing state is visible while the request is in flight.
    expect(
      await screen.findByRole("button", { name: "Segmenting…" }),
    ).toBeDisabled();
    expect(screen.getByText("Segmenting clauses…")).toBeInTheDocument();
    // A second activation before React re-renders must not
    // double-submit: the in-flight guard drops it.
    await user.click(button).catch(() => undefined);
    expect(
      calls.filter((c) => c.method === "POST" && c.url.includes(SEGMENT_URL_PART)),
    ).toHaveLength(1);
    release(jsonResponse(segmentBody()));
    expect(
      await screen.findByText(/Segmented 15 clauses/),
    ).toBeInTheDocument();
    expect(
      calls.filter((c) => c.method === "POST" && c.url.includes(SEGMENT_URL_PART)),
    ).toHaveLength(1);
  });

  it("requires confirmation when a segmentation exists, and Cancel sends nothing", async () => {
    const { mock, calls } = stubFetch({ existingCount: 15 });
    vi.stubGlobal("fetch", mock);
    const user = userEvent.setup();
    const { onSegmented } = renderAction();
    const button = await triggerButton();
    await user.click(button);
    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveTextContent(/Replace the existing segmentation/);
    expect(dialog).toHaveTextContent(
      /will replace it: the current clauses will be deleted and replaced with a fresh set, including new clause IDs/,
    );
    expect(dialog).toHaveTextContent(
      /previously verified evidence that refers to the old clause IDs will become stale/,
    );
    expect(
      calls.filter((c) => c.method === "POST" && c.url.includes(SEGMENT_URL_PART)),
    ).toHaveLength(0);
    // Cancel: no request, dialog closes, focus returns to trigger.
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(onSegmented).not.toHaveBeenCalled();
    expect(
      calls.filter((c) => c.method === "POST" && c.url.includes(SEGMENT_URL_PART)),
    ).toHaveLength(0);
    expect(document.activeElement).toBe(button);
    // Confirming replaces: one request, then success.
    await user.click(button);
    await screen.findByRole("alertdialog");
    await user.click(
      screen.getByRole("button", { name: "Replace clauses" }),
    );
    expect(
      await screen.findByText(/Segmented 15 clauses using m2c-rules-1/),
    ).toBeInTheDocument();
    expect(
      calls.filter((c) => c.method === "POST" && c.url.includes(SEGMENT_URL_PART)),
    ).toHaveLength(1);
    expect(onSegmented).toHaveBeenCalledTimes(1);
  });

  it("Escape closes the confirm dialog without segmenting", async () => {
    const { mock, calls } = stubFetch({ existingCount: 15 });
    vi.stubGlobal("fetch", mock);
    const user = userEvent.setup();
    renderAction();
    const button = await triggerButton();
    await user.click(button);
    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toBeInTheDocument();
    // Focus starts on the safe action (Cancel).
    expect(document.activeElement).toHaveTextContent("Cancel");
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(document.activeElement).toBe(button);
    expect(
      calls.filter((c) => c.method === "POST" && c.url.includes(SEGMENT_URL_PART)),
    ).toHaveLength(0);
  });

  it("shows the plain-language 409 message (never a raw code) and retries successfully", async () => {
    const { mock, calls } = stubFetch({
      existingCount: 0,
      segmentError: {
        status: 409,
        code: "CONFLICT",
        message:
          "Only a ready or partially extracted document version can be segmented.",
      },
    });
    vi.stubGlobal("fetch", mock);
    const user = userEvent.setup();
    const { onSegmented } = renderAction();
    await user.click(await triggerButton());
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(
      /Only a ready or partially extracted document version can be segmented/,
    );
    expect(alert.textContent).not.toMatch(/CONFLICT/);
    expect(alert.textContent).not.toMatch(/409/);
    expect(onSegmented).not.toHaveBeenCalled();
    // Retry re-issues the request; this time the server answers.
    mock.mockImplementation((url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      calls.push({ method, url });
      if (url.includes(CLAUSES_URL_PART)) {
        return Promise.resolve(jsonResponse({ items: [], total: 0 }));
      }
      return Promise.resolve(jsonResponse(segmentBody()));
    });
    await user.click(screen.getByRole("button", { name: "Retry segmentation" }));
    expect(
      await screen.findByText(/Segmented 15 clauses using m2c-rules-1/),
    ).toBeInTheDocument();
    expect(onSegmented).toHaveBeenCalledTimes(1);
    expect(
      calls.filter((c) => c.method === "POST" && c.url.includes(SEGMENT_URL_PART)),
    ).toHaveLength(2);
  });

  it("shows a plain message for a network failure and offers retry", async () => {
    const { mock } = stubFetch({
      existingCount: 0,
      segmentError: {
        status: 0,
        code: "NETWORK_ERROR",
        message: "Could not reach the local API.",
      },
    });
    vi.stubGlobal("fetch", mock);
    const user = userEvent.setup();
    renderAction();
    await user.click(await triggerButton());
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/Could not reach the local API/);
    expect(
      screen.getByRole("button", { name: "Retry segmentation" }),
    ).toBeInTheDocument();
  });

  it("renders nothing when the version is not visible to the caller (404 on the clause list)", async () => {
    const mock = vi.fn((url: string) => {
      if (url.includes(CLAUSES_URL_PART)) {
        return Promise.resolve(
          jsonResponse(
            {
              error: {
                code: "RESOURCE_NOT_FOUND",
                message: "The requested resource was not found.",
              },
            },
            false,
            404,
          ),
        );
      }
      return Promise.resolve(jsonResponse({}));
    });
    vi.stubGlobal("fetch", mock);
    renderAction();
    // Give the mount fetch a chance to resolve, then assert the
    // action never appeared.
    await vi.waitFor(() => expect(mock).toHaveBeenCalled());
    await new Promise((r) => setTimeout(r, 50));
    expect(
      screen.queryByRole("button", { name: "Segment clauses" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("region", { name: "Segmentation" }),
    ).not.toBeInTheDocument();
  });

  it("has no edit, approve, reject, or risk controls, and announces status via aria-live", async () => {
    const { mock } = stubFetch({ existingCount: 0 });
    vi.stubGlobal("fetch", mock);
    renderAction();
    await triggerButton();
    const section = screen.getByRole("region", { name: "Segmentation" });
    expect(
      within(section).queryByRole("button", { name: /approve/i }),
    ).not.toBeInTheDocument();
    expect(
      within(section).queryByRole("button", { name: /reject/i }),
    ).not.toBeInTheDocument();
    expect(
      within(section).queryByRole("button", { name: /edit/i }),
    ).not.toBeInTheDocument();
    expect(section.textContent).not.toMatch(/risk/i);
    expect(section.querySelector('[aria-live="polite"]')).not.toBeNull();
  });

  it("uses the singular 'clause' for a one-clause result", async () => {
    const mock = vi.fn((url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      if (url.includes(CLAUSES_URL_PART)) {
        return Promise.resolve(jsonResponse({ items: [], total: 0 }));
      }
      if (method === "POST") {
        return Promise.resolve(jsonResponse(segmentBody(1)));
      }
      return Promise.resolve(jsonResponse({}));
    });
    vi.stubGlobal("fetch", mock);
    const user = userEvent.setup();
    renderAction();
    await user.click(await triggerButton());
    expect(
      await screen.findByText(/Segmented 1 clause using m2c-rules-1/),
    ).toBeInTheDocument();
  });
});

describe("segmentErrorMessage", () => {
  it("maps 409 to the server's plain-language message, never the code", () => {
    expect(
      segmentErrorMessage(
        new ApiError(
          409,
          "CONFLICT",
          "Only a ready or partially extracted document version can be segmented.",
        ),
      ),
    ).toBe(
      "Only a ready or partially extracted document version can be segmented.",
    );
  });

  it("maps 404, 401, 429, and network failures to plain words", () => {
    expect(segmentErrorMessage(new ApiError(404, "RESOURCE_NOT_FOUND", "x"))).toMatch(
      /no longer available/,
    );
    expect(segmentErrorMessage(new ApiError(401, "UNAUTHENTICATED", "x"))).toMatch(
      /session has expired/,
    );
    expect(segmentErrorMessage(new ApiError(429, "RATE_LIMITED", "x"))).toMatch(
      /Too many requests/,
    );
    expect(
      segmentErrorMessage(new ApiError(0, "NETWORK_ERROR", "x")),
    ).toMatch(/Could not reach the local API/);
    expect(segmentErrorMessage(new Error("boom"))).toBe(
      "Segmentation failed. Try again.",
    );
  });
});
