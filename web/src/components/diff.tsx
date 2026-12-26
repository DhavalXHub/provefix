import { cn } from "@/lib/utils";

type Line = { kind: "added" | "removed" | "same" | "gap"; text: string; old?: number; new?: number };
type File = { path: string; isNew: boolean; lines: Line[] };

const SIGN = { added: "+", removed: "-", same: " ", gap: "" };
const SPOKEN = { added: "Added: ", removed: "Removed: ", same: "", gap: "" };

export function parseDiff(patch: string): File[] {
  const files: File[] = [];
  let oldLine = 0;
  let newLine = 0;
  for (const line of patch.split("\n")) {
    const file = files.at(-1);
    if (line.startsWith("diff --git ")) {
      files.push({ path: line.replace(/^diff --git a\/.* b\//, ""), isNew: false, lines: [] });
      oldLine = 0;
    } else if (!file) {
      continue;
    } else if (line.startsWith("new file")) {
      file.isNew = true;
    } else if (line.startsWith("@@")) {
      const start = /-(\d+)(?:,\d+)? \+(\d+)/.exec(line);
      if (oldLine) file.lines.push({ kind: "gap", text: "" });
      oldLine = Math.max(Number(start?.[1] ?? 1), 1);
      newLine = Number(start?.[2] ?? 1);
    } else if (oldLine && line.startsWith("+")) {
      file.lines.push({ kind: "added", text: line.slice(1), new: newLine++ });
    } else if (oldLine && line.startsWith("-")) {
      file.lines.push({ kind: "removed", text: line.slice(1), old: oldLine++ });
    } else if (oldLine && line.startsWith(" ")) {
      file.lines.push({ kind: "same", text: line.slice(1), old: oldLine++, new: newLine++ });
    }
  }
  return files;
}

/** A diff that also works on a phone and with a screen reader: long lines wrap, and each change has a sign and a word. */
export function Diff({ file }: { file: File }) {
  return (
    <figure className="border-y border-border bg-sheet">
      <figcaption className="flex flex-wrap justify-between gap-x-4 border-b border-border px-3 py-2 font-mono text-sm">
        <span className="break-all">{file.path}</span>
        {file.isNew && <span className="font-sans text-muted-foreground">New file</span>}
      </figcaption>
      <table className="w-full table-fixed border-collapse font-mono text-sm leading-6">
        <caption className="sr-only">Changes in {file.path}</caption>
        <colgroup>
          <col className="w-10 sm:w-12" />
          <col className="w-5" />
          <col />
        </colgroup>
        <tbody>
          {file.lines.map((line, index) => (
            <tr
              key={index}
              className={cn(line.kind === "added" && "bg-passed-soft", line.kind === "removed" && "bg-failed-soft")}
            >
              <td className="pr-2 text-right align-top text-muted-foreground select-none">
                {line.kind === "gap" ? "…" : (line.new ?? line.old)}
              </td>
              <td aria-hidden className="text-center align-top select-none">
                {SIGN[line.kind]}
              </td>
              <td className="pr-3 align-top break-words whitespace-pre-wrap">
                <span className="sr-only">{SPOKEN[line.kind]}</span>
                {line.text || " "}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}
