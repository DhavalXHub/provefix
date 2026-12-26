import { Check, Octagon } from "lucide-react";

import { InlineCode } from "@/components/issue-text";
import { Output } from "@/components/output";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";
import type { Step } from "@/data/types";
import { count, duration } from "@/lib/words";

function readable(answer: string): string {
  try {
    return JSON.stringify(JSON.parse(answer), null, 2).replaceAll("\\n", "\n");
  } catch {
    return answer;
  }
}

export function RunSteps({ steps }: { steps: Step[] }) {
  return (
    <Accordion type="multiple" className="border-b border-border">
      {steps.map((step, place) => {
        const tokens = step.model_calls.reduce((sum, call) => sum + call.input_tokens + call.output_tokens, 0);
        const Icon = step.ok ? Check : Octagon;
        return (
          <AccordionItem key={place} value={String(place)} className="border-t border-border not-last:border-b-0">
            <AccordionTrigger className="min-h-11 items-start gap-4 py-4 text-base hover:no-underline">
              <span className="grid flex-1 gap-x-6 gap-y-1 sm:grid-cols-[1fr_auto]">
                <span className="flex items-center gap-2 font-semibold">
                  <Icon aria-hidden className="size-4 shrink-0" strokeWidth={2.5} />
                  {step.name}
                  <span className="sr-only">{step.ok ? "(done)" : "(stopped here)"}</span>
                </span>
                <span className="text-sm font-normal text-muted-foreground">
                  {duration(step.seconds)}
                  {tokens > 0 && `, ${count(tokens, "token")}`}
                </span>
                <span className="font-normal break-words text-muted-foreground sm:col-span-2"><InlineCode text={step.summary} /></span>
              </span>
            </AccordionTrigger>
            <AccordionContent className="space-y-6 pb-6 text-base">
              {step.commands.map((command, index) => (
                <div key={`command-${index}`} className="space-y-2">
                  <h4 className="text-sm font-semibold">
                    Command {index + 1}, exit code {command.exit_code}, {duration(command.seconds)}
                  </h4>
                  <Output label={`Command ${index + 1}`} text={command.command} />
                  <Output label={`Output of command ${index + 1}`} text={command.output} />
                </div>
              ))}
              {step.model_calls.map((call, index) => (
                <div key={`call-${index}`} className="space-y-2">
                  <h4 className="text-sm font-semibold">
                    Asked {call.model} to {call.purpose}. {count(call.input_tokens, "token")} in,{" "}
                    {count(call.output_tokens, "token")} out, {duration(call.seconds)}
                  </h4>
                  <Output label="Question to the model" text={call.prompt} />
                  <Output label="Answer of the model" text={readable(call.answer)} />
                </div>
              ))}
              {step.commands.length + step.model_calls.length === 0 && (
                <p className="text-muted-foreground">This step used fixed rules, so there is no output to show.</p>
              )}
            </AccordionContent>
          </AccordionItem>
        );
      })}
    </Accordion>
  );
}
