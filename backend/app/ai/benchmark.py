"""Stage 3.5 v1. Fixed synthetic inputs and labels written before the first run."""

from dataclasses import dataclass

from app.ai.base import Category


@dataclass(frozen=True)
class Expected:
    category: Category
    action: str
    deadline_date: str | None
    eligibility_text: str | None
    needs_review: bool


@dataclass(frozen=True)
class Case:
    code: str
    subject: str  # The extraction contract uses the full subject as the title.
    body: str
    expected: Expected | None  # None means zero drafts.


CASES = (
    Case(
        "N01", "Database indexing assignment",
        "Submit your index comparison worksheet by 18 March 2027.",
        Expected("assignment", "Submit", "2027-03-18", None, False),
    ),
    Case(
        "N02", "Signals lab assignment",
        "Upload the frequency response plots by next Friday.",
        Expected("assignment", "Upload", None, None, True),
    ),
    Case(
        "N03", "Campus mapping internship",
        "Apply by 2027-04-09. Eligibility: Final-year civil engineering students.",
        Expected("internship", "Apply", "2027-04-09", "Final-year civil engineering students", False),
    ),
    Case(
        "N04", "Embedded systems internship",
        "Apply before 15 June. Eligibility: ECE students with CGPA of at least 8.0.",
        Expected("internship", "Apply", None, "ECE students with CGPA of at least 8.0", True),
    ),
    Case(
        "N05", "Green campus scholarship",
        "Apply by 30 April 2027. The eligibility rules will be published later.",
        Expected("scholarship", "Apply", "2027-04-30", None, True),
    ),
    Case(
        "N06", "Alumni scholarship",
        "Applications close on 9 May 2027. Open to all first-year students. "
        "Apply through the student portal.",
        Expected("scholarship", "Apply", "2027-05-09", "Open to all first-year students", False),
    ),
    Case(
        "N07", "Solar design workshop",
        "The workshop starts on 22 August 2027. Register by 16 August 2027. Open to all students.",
        Expected("event", "Register", "2027-08-16", "Open to all students", False),
    ),
    Case(
        "N08", "Student research webinar",
        "Register for the webinar on 19 July 2027. Registration closes soon. Open to all departments.",
        Expected("event", "Register", None, "Open to all departments", True),
    ),
    Case(
        "N09", "Compiler design exam",
        "Pay the exam fee by 2027-05-03. Eligibility: Sixth semester students.",
        Expected("exam", "Pay", "2027-05-03", "Sixth semester students", False),
    ),
    Case(
        "N10", "Computer networks quiz",
        "Complete the practice quiz by 04/05. Eligibility: Second-year IT students.",
        Expected("exam", "Complete", None, "Second-year IT students", True),
    ),
    Case(
        "N11", "Headphone festival",
        "Buy a pair of headphones by 20 March 2027 for a 15 percent discount at the campus shop.",
        None,
    ),
    Case(
        "N12", "Annual day photos",
        "The photography club shared pictures from last week's celebrations. Thanks to our volunteers!",
        None,
    ),
)

BENCHMARK_NOTICES = {case.subject: case.body for case in CASES}
