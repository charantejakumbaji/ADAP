import type { ComponentProps } from "react"
import { cn } from "@/lib/utils"

const control = "block min-h-11 w-full rounded-sm border border-input bg-card px-3 py-2.5 text-base text-foreground font-normal leading-[1.4] placeholder:text-muted-foreground aria-invalid:border-destructive disabled:cursor-not-allowed disabled:bg-muted"

export function Input({ className, ...props }: ComponentProps<"input">) {
  return <input data-slot="input" className={cn(control, className)} {...props} />
}

export function Textarea({ className, ...props }: ComponentProps<"textarea">) {
  return <textarea data-slot="textarea" className={cn(control, "min-h-24 resize-y", className)} {...props} />
}
