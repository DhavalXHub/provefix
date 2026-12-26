type Line = { kind: "added" | "removed" | "same" | "gap"; text: string; old?: number; new?: number };
export type FileDiff = { path: string; isNew: boolean; lines: Line[] };

export function parseDiff(patch: string): FileDiff[] {
  const files: FileDiff[] = [];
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
