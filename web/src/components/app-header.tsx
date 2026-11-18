import { FileText } from "lucide-react";
import Link from "next/link";

/** Minimal top navigation for the M0 shell (DESIGN.md §5). */
export function AppHeader() {
  return (
    <header className="border-b border-border bg-surface">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
        <Link href="/dashboard" className="flex items-center gap-2 font-semibold">
          <FileText className="size-5 text-primary" aria-hidden />
          <span>PactScope</span>
        </Link>
        <nav aria-label="Primary" className="flex flex-wrap items-center gap-4 text-sm">
          <Link href="/dashboard" className="text-foreground hover:underline">
            Dashboard
          </Link>
          <Link href="/contracts" className="text-foreground hover:underline">
            Contracts
          </Link>
          <span className="text-muted-foreground" title="Not available in M0">
            Reports (soon)
          </span>
          <span className="text-muted-foreground" title="Not available in M0">
            Settings (soon)
          </span>
        </nav>
        <span className="ml-auto hidden text-xs text-muted-foreground sm:inline">
          Local development build
        </span>
      </div>
    </header>
  );
}
