import { cn } from "@/lib/utils";

/** Raw text from a program. It scrolls inside its own box and can be reached with the keyboard. */
export function Output({ text, label, whole = false }: { text: string; label: string; whole?: boolean }) {
  return (
    <pre
      tabIndex={0}
      role="region"
      aria-label={label}
      className={cn(
        "overflow-auto border-y border-border bg-sheet px-3 py-2 font-mono text-sm leading-6 break-words whitespace-pre-wrap",
        !whole && "max-h-96",
      )}
    >
      {text.trimEnd() || "No output"}
    </pre>
  );
}
