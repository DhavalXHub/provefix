import { Check, Octagon } from "lucide-react";

import { cn } from "@/lib/utils";

export function Status({ proven, className }: { proven: boolean; className?: string }) {
  const Icon = proven ? Check : Octagon;
  return (
    <span className={cn("inline-flex items-center gap-1.5 font-semibold", proven && "text-passed", className)}>
      <Icon aria-hidden className="size-[1.1em]" strokeWidth={2.5} />
      {proven ? "Proven" : "Stopped"}
    </span>
  );
}
