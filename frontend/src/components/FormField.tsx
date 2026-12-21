import type { ComponentProps } from "react"
import { Input, Textarea } from "@/components/ui/input"
import { Label } from "@/components/ui/label"

type FieldProps = {
  label: string
  name: string
  error?: string
  hint?: string
  multiline?: boolean
} & Pick<ComponentProps<"input">,
  "autoComplete" | "type" | "defaultValue" | "placeholder" | "required" | "inputMode"
>

export function FormField({ name, label, error, hint, multiline, type, ...props }: FieldProps) {
  const describedBy = [hint && name + "-hint", error && name + "-error"].filter(Boolean).join(" ")
  const attributes = {
    id: name,
    name,
    "aria-invalid": Boolean(error),
    "aria-describedby": describedBy || undefined,
  }

  return (
    <div className="min-w-0 space-y-1.5">
      <Label htmlFor={name}>{label}</Label>
      {multiline ? <Textarea {...attributes} {...props} /> : <Input {...attributes} {...props} type={type} />}
      {hint && <p id={name + "-hint"} className="text-caption text-muted-foreground">{hint}</p>}
      {error && <p id={name + "-error"} className="text-caption font-medium text-destructive">{error}</p>}
    </div>
  )
}
