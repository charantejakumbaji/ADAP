import type { ComponentProps } from "react"
import { cn } from "@/lib/utils"

export function Card({ className, ...props }: ComponentProps<"div">) {
  return (
    <div
      data-slot="card"
      className={cn("min-w-0 rounded-lg border bg-card p-4.5 text-card-foreground shadow-card stack:p-6", className)}
      {...props}
    />
  )
}
