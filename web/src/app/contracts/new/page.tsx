"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";

import { AppHeader } from "@/components/app-header";
import { Button } from "@/components/ui/button";
import { ApiError, createContract } from "@/lib/api";

/**
 * New contract form (M1). Creates the contract in the caller's
 * (first) organisation — the client never supplies an organisation id.
 */
export default function NewContractPage() {
  const router = useRouter();
  const [title, setTitle] = useState("");
  const [contractType, setContractType] = useState("");
  const [counterparty, setCounterparty] = useState("");
  const [governingLaw, setGoverningLaw] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const token = sessionStorage.getItem("pactscope_token");
    if (!token) {
      router.push("/sign-in");
      return;
    }
    setError(null);
    setBusy(true);
    try {
      const created = await createContract(token, {
        title: title.trim(),
        contract_type: contractType.trim() || null,
        counterparty_name: counterparty.trim() || null,
        governing_law: governingLaw.trim() || null,
      });
      router.push(`/contracts/${created.id}`);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Could not reach the local API.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen bg-background">
      <AppHeader />
      <main className="mx-auto max-w-2xl px-4 py-8">
        <h1 className="text-2xl font-semibold">New contract</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Create a contract, then upload its document for extraction.
        </p>
        <form onSubmit={onSubmit} className="mt-8 space-y-4">
          <div>
            <label htmlFor="title" className="block text-sm font-medium">
              Title
            </label>
            <input
              id="title"
              name="title"
              type="text"
              required
              maxLength={500}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Master Services Agreement — Meridian Fabricators"
              className="mt-1 w-full rounded-md border border-border bg-surface-raised px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-ring"
            />
          </div>
          <div>
            <label htmlFor="contract_type" className="block text-sm font-medium">
              Contract type <span className="text-muted-foreground">(optional)</span>
            </label>
            <input
              id="contract_type"
              name="contract_type"
              type="text"
              maxLength={100}
              value={contractType}
              onChange={(e) => setContractType(e.target.value)}
              placeholder="e.g. service_agreement, nda, supply"
              className="mt-1 w-full rounded-md border border-border bg-surface-raised px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-ring"
            />
          </div>
          <div>
            <label htmlFor="counterparty" className="block text-sm font-medium">
              Counterparty <span className="text-muted-foreground">(optional)</span>
            </label>
            <input
              id="counterparty"
              name="counterparty"
              type="text"
              maxLength={500}
              value={counterparty}
              onChange={(e) => setCounterparty(e.target.value)}
              className="mt-1 w-full rounded-md border border-border bg-surface-raised px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-ring"
            />
          </div>
          <div>
            <label htmlFor="governing_law" className="block text-sm font-medium">
              Governing law <span className="text-muted-foreground">(optional)</span>
            </label>
            <input
              id="governing_law"
              name="governing_law"
              type="text"
              maxLength={200}
              value={governingLaw}
              onChange={(e) => setGoverningLaw(e.target.value)}
              placeholder="e.g. Pakistan"
              className="mt-1 w-full rounded-md border border-border bg-surface-raised px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-ring"
            />
          </div>
          {error ? (
            <p role="alert" className="text-sm text-priority-high">
              {error}
            </p>
          ) : null}
          <div className="flex gap-2">
            <Button type="submit" disabled={busy}>
              {busy ? "Creating…" : "Create contract"}
            </Button>
            <Button
              type="button"
              variant="secondary"
              onClick={() => router.push("/contracts")}
            >
              Cancel
            </Button>
          </div>
        </form>
      </main>
    </div>
  );
}
