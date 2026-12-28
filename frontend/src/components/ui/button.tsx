import type { ComponentProps } from "react"
import { Slot } from "@radix-ui/react-slot"
import { cva, type VariantProps } from "class-variance-authority"
import { cn } from "@/lib/utils"

const buttonVariants = cva(
  "inline-flex min-h-11 items-center justify-center gap-2 rounded-sm px-4 py-2 text-center text-control font-semibold leading-[1.35] disabled:cursor-not-allowed disabled:bg-muted disabled:text-muted-foreground disabled:shadow-none",
  {
    variants: {
      variant: {
        default: "bg-primary text-primary-foreground hover:bg-primary-hover",
        outline: "border border-input bg-card hover:bg-muted",
        secondary: "bg-accent text-accent-foreground hover:bg-accent-hover",
        ghost: "text-muted-foreground hover:bg-muted hover:text-foreground",
        link: "px-0 text-accent-foreground underline-offset-4 hover:underline",
      },
    },
    defaultVariants: { variant: "default" },
  },
)

type ButtonProps = ComponentProps<"button"> & VariantProps<typeof buttonVariants> & {
  asChild?: boolean
}

export function Button({ className, variant, asChild, ...props }: ButtonProps) {
  const Component = asChild ? Slot : "button"
  return <Component data-slot="button" className={cn(buttonVariants({ variant }), className)} {...props} />
}
