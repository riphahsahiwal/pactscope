import { FileText } from "lucide-react";
import Link from "next/link";

/** Minimal top navigation for the M0 shell (DESIGN.md §5). */
export function AppHeader() {
  return (
    <header className="border-b border-border bg-surface">
      <div className="mx-auto flex max-w-7xl items-center gap-6 px-4 py-3">
        <Link href="/dashboard" className="flex items-center gap-2 font-semibold">
          <FileText className="size-5 text-primary" aria-hidden />
          <span>PactScope</span>
        </Link>
        <nav aria-label="Primary" className="flex items-center gap-4 text-sm">
          <Link href="/dashboard" className="text-foreground hover:underline">
            Dashboard
          </Link>
          <span className="text-muted-foreground" title="Not available in M0">
            Contracts (soon)
          </span>
          <span className="text-muted-foreground" title="Not available in M0">
            Reports (soon)
          </span>
          <span className="text-muted-foreground" title="Not available in M0">
            Settings (soon)
          </span>
        </nav>
        <span className="ml-auto text-xs text-muted-foreground">
          Local development build
        </span>
      </div>
    </header>
  );
}
