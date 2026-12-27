import { Output } from "@/components/output";

/** One paragraph of plain text in which `code` looks like code and **words** are bold. */
export function InlineCode({ text }: { text: string }) {
  return text.split(/`([^`\n]+)`/).map((piece, position) =>
    position % 2 === 1 ? (
      <code key={position} className="bg-muted px-1 font-mono">
        {piece}
      </code>
    ) : (
      piece.split(/\*\*(?=\S)([^*\n]+)(?<=\S)\*\*/).map((words, place) =>
        place % 2 === 1 ? <strong key={`${position}-${place}`}>{words}</strong> : words,
      )
    ),
  );
}

/** The issue as plain text. Only marks for code and bold words are read, so nothing in an issue can become a link, an image or HTML. */
export function IssueText({ text }: { text: string }) {
  if (!text.trim()) return <p>The issue has no text.</p>;
  return (
    <div className="space-y-3 [&>p]:max-w-text">
      {text.split(/```\w*\n([\s\S]*?)```/).map((part, index) =>
        index % 2 === 1 ? (
          <Output key={index} label="Code in the issue" text={part} />
        ) : (
          part.trim() && (
            <p key={index} className="break-words whitespace-pre-wrap">
              <InlineCode text={part.trim()} />
            </p>
          )
        ),
      )}
    </div>
  );
}
