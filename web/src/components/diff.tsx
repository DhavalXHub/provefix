import type { FileDiff } from "@/lib/diff";
import { cn } from "@/lib/utils";

const SIGN = { added: "+", removed: "-", same: " ", gap: "" };
const SPOKEN = { added: "Added", removed: "Removed", same: "", gap: "" };

/** A diff that also works on a phone and with a screen reader: long lines wrap, and each change has a sign and a word. */
export function Diff({ file }: { file: FileDiff }) {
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
        <thead className="sr-only">
          <tr>
            <th scope="col">Line</th>
            <th scope="col">Change</th>
            <th scope="col">Code</th>
          </tr>
        </thead>
        <tbody>
          {file.lines.map((line, index) => (
            <tr
              key={index}
              className={cn(line.kind === "added" && "bg-added", line.kind === "removed" && "bg-muted text-muted-foreground")}
            >
              <td className="pr-2 text-right align-top text-muted-foreground select-none">
                {line.kind === "gap" ? "…" : (line.new ?? line.old)}
              </td>
              <td className="text-center align-top font-bold select-none">
                <span aria-hidden>{SIGN[line.kind]}</span>
                <span className="sr-only">{SPOKEN[line.kind]}</span>
              </td>
              <td className="pr-3 align-top break-words whitespace-pre-wrap">
                {line.text || " "}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}
