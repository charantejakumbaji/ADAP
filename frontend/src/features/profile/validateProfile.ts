import type { FieldErrors, ProfileFields } from "@/api/client"
import type { Validation } from "@/lib/useFormSubmit"

export function validateProfile(form: FormData): Validation<ProfileFields> {
  const errors: FieldErrors = {}
  const read = (name: string) => String(form.get(name) ?? "").trim()

  function requiredText(name: string) {
    const value = read(name)
    if (value.length < 2 || value.length > 120) errors[name] = "Enter 2 to 120 characters."
    return value
  }

  function wholeNumber(name: string, min: number, max: number, required = false) {
    const value = read(name)
    if (!value && !required) return null
    const number = Number(value)
    if (!/^\d+$/.test(value) || number < min || number > max) {
      errors[name] = `Enter a whole number from ${min} to ${max}.`
    }
    return number
  }

  function list(name: string) {
    const value = read(name)
    if (!value) return []
    const items = value.split(",").map(item => item.trim())
    if (items.length > 20 || items.some(item => !item || item.length > 50)) {
      errors[name] = "Enter up to 20 items, each 1 to 50 characters long."
    } else if (new Set(items.map(item => item.toLowerCase())).size !== items.length) {
      errors[name] = "Remove duplicate entries."
    }
    return items
  }

  const cgpa = read("cgpa")
  if (cgpa && (!/^\d+(\.\d{1,2})?$/.test(cgpa) || Number(cgpa) > 10)) {
    errors.cgpa = "Enter a CGPA from 0 to 10 with up to two decimal places."
  }
  const goals = read("career_goals")
  if (goals.length > 500) errors.career_goals = "Keep career goals to 500 characters."

  const data = {
    college: requiredText("college"),
    department: requiredText("department"),
    academic_year: wholeNumber("academic_year", 1, 6, true)!,
    graduation_year: wholeNumber("graduation_year", 2000, 2100),
    cgpa: cgpa ? Number(cgpa) : null,
    active_backlogs: wholeNumber("active_backlogs", 0, 100),
    skills: list("skills"),
    interests: list("interests"),
    career_goals: goals,
  }
  return { data, errors }
}
