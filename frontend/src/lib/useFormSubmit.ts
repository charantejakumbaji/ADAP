import { useRef, useState, type FormEvent } from "react"
import { ApiError, errorMessage, type FieldErrors } from "@/api/client"

export type Validation<T> = { errors: FieldErrors; data: T }

export function useFormSubmit<T>(validate: (data: FormData) => Validation<T>, submit: (data: T) => Promise<void>) {
  const form = useRef<HTMLFormElement>(null)
  const [errors, setErrors] = useState<FieldErrors>({})
  const [failure, setFailure] = useState("")
  const [submitting, setSubmitting] = useState(false)

  function showErrors(next: FieldErrors, message: string) {
    setErrors(next)
    setFailure(message)
    // Wait for inline errors and aria-describedby to be present before focusing.
    requestAnimationFrame(() => {
      form.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus()
    })
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting) return
    const result = validate(new FormData(event.currentTarget))
    if (Object.keys(result.errors).length) {
      showErrors(result.errors, "Check the highlighted fields and try again.")
      return
    }

    setFailure("")
    setErrors({})
    setSubmitting(true)
    try {
      await submit(result.data)
    } catch (error) {
      showErrors(error instanceof ApiError ? error.fields : {}, errorMessage(error))
    } finally {
      setSubmitting(false)
    }
  }

  return { form, errors, failure, submitting, onSubmit }
}
