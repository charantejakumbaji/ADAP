import type { ComponentProps } from "react"
import { cn } from "@/lib/utils"

const styles = {
  destructive: "bg-danger-soft text-destructive",
  info: "bg-info-soft text-info",
  success: "bg-success-soft text-success",
  warning: "bg-warning-soft text-warning",
}

type AlertProps = ComponentProps<"div"> & { variant: keyof typeof styles }

export function Alert({ className, variant, ...props }: AlertProps) {
  return (
    <div
      data-slot="alert"
      role={variant === "destructive" ? "alert" : "status"}
      className={cn("flex items-start gap-2.5 rounded-md p-4 text-control", styles[variant], className)}
      {...props}
    />
  )
}
