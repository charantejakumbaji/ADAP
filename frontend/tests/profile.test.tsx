import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { MemoryRouter } from "react-router-dom"
import { describe, expect, it, vi } from "vitest"
import { ApiError, type Profile } from "@/api/client"
import { ProfileForm } from "@/features/profile/ProfileForm"

const profile: Profile = {
  college: "Sample College", department: "IT", academic_year: 3, graduation_year: 2027,
  cgpa: 8.1, active_backlogs: null, skills: ["Python"], interests: ["Research"],
  career_goals: "", version: 1, profile_complete: true,
}

function renderForm(initial: Profile | null = profile) {
  const save = vi.fn().mockResolvedValue(undefined)
  render(<MemoryRouter><ProfileForm profile={initial} setup={!initial} save={save} /></MemoryRouter>)
  return save
}

function change(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } })
}

function submit() {
  fireEvent.click(screen.getByRole("button", { name: /Save/ }))
}

describe("student profile", () => {
  it("requires only college, department and year of study", async () => {
    const save = renderForm(null)
    submit()
    expect(save).not.toHaveBeenCalled()
    await waitFor(() => expect(screen.getByLabelText("College")).toHaveFocus())
    change("College", "  Sample College  ")
    change("Department", "IT")
    change("Year of study", "3")
    submit()
    expect(save).toHaveBeenCalledWith({
      college: "Sample College", department: "IT", academic_year: 3,
      graduation_year: null, cgpa: null, active_backlogs: null,
      interests: [], skills: [], career_goals: "",
    })
    expect(await screen.findByText("Profile saved.")).toBeVisible()
  })

  it.each([
    ["College", " "], ["Department", "X"], ["Year of study", "7"],
    ["Graduation year", "2101"], ["CGPA out of 10", "10.01"], ["CGPA out of 10", "9.123"],
    ["Active backlogs", "-1"], ["Active backlogs", "1.5"],
    ["Skills", "Python, python"], ["Interests", "x".repeat(51)], ["Career goals", "x".repeat(501)],
  ])("rejects an invalid %s without posting", (label, value) => {
    const save = renderForm()
    change(label, value)
    submit()
    expect(screen.getByLabelText(label)).toHaveAttribute("aria-invalid", "true")
    expect(save).not.toHaveBeenCalled()
  })

  it("preserves explicit zero, normalizes lists and omits server-owned fields", async () => {
    const save = renderForm()
    change("Active backlogs", "0")
    change("CGPA out of 10", "0")
    change("Skills", " SQL, Java ")
    submit()
    expect(save).toHaveBeenCalledWith({
      college: profile.college, department: "IT", academic_year: 3, graduation_year: 2027,
      cgpa: 0, active_backlogs: 0, skills: ["SQL", "Java"], interests: ["Research"], career_goals: "",
    })
    expect(await screen.findByText("Profile saved.")).toBeVisible()
  })

  it("links server errors to the field without discarding unsaved edits", async () => {
    const save = renderForm()
    save.mockRejectedValueOnce(new ApiError(422, "Check your profile.", { department: "Check the department." }))
    change("Department", "Information Technology")
    submit()
    const field = screen.getByLabelText("Department")
    expect(await screen.findByRole("alert")).toHaveTextContent("Check your profile.")
    expect(field).toHaveValue("Information Technology")
    expect(field).toHaveAccessibleDescription("Check the department.")
    await waitFor(() => expect(field).toHaveFocus())
  })
})
