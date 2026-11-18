"""
CSV importer for quiz questions.

CSV format (header row required, exact column names):

    question,choice_1,choice_2,choice_3,choice_4,correct_index,points,explanation

- question       : the question text (required, non-empty)
- choice_1..4    : up to four answer choices (at least 2 required)
- correct_index  : 1, 2, 3, or 4 — which choice is correct (required)
- points         : integer ≥ 1 (optional; default 1)
- explanation    : free text (optional; may be blank)
"""

import csv
import io
from dataclasses import dataclass, field
from typing import List, Optional

from django.db import transaction

from .models import Question, Choice


@dataclass
class ParsedRow:
    line: int
    reg_number: str = ""          # unused for questions; kept so the template is shared
    first_name: str = ""          # unused for questions
    last_name: str = ""           # unused for questions
    question: str = ""
    choices: List[str] = field(default_factory=list)
    correct_index: Optional[int] = None
    points: int = 1
    explanation: str = ""
    status: str = "ok"            # ok | invalid | skipped
    reason: str = ""


REQUIRED_COLUMNS = {
    "question", "choice_1", "choice_2", "correct_index",
}

MAX_CHOICES = 4


def parse_csv(raw_bytes: bytes) -> List[ParsedRow]:
    """
    Parse the CSV bytes and return a list of ParsedRow objects with a status
    for each row. Never raises — all errors are captured as `status = invalid`.
    """
    try:
        text = raw_bytes.decode("utf-8-sig")  # handles BOM from Excel
    except UnicodeDecodeError:
        raise ValueError("CSV must be UTF-8 encoded.")

    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise ValueError("CSV appears empty or has no header row.")

    # Normalise header names (lowercase, strip whitespace)
    reader.fieldnames = [f.strip().lower() for f in reader.fieldnames]
    missing = REQUIRED_COLUMNS - set(reader.fieldnames)
    if missing:
        raise ValueError(f"CSV is missing required columns: {sorted(missing)}")

    rows: List[ParsedRow] = []
    for i, raw in enumerate(reader, start=2):   # 2 = first data row after header
        row = ParsedRow(line=i)

        # Question text
        row.question = (raw.get("question") or "").strip()

        # Choices: gather non-blank from choice_1..choice_4
        choices = []
        for n in range(1, MAX_CHOICES + 1):
            v = (raw.get(f"choice_{n}") or "").strip()
            if v:
                choices.append(v)
        row.choices = choices

        if not row.question:
            row.status, row.reason = "invalid", "Question text is empty"
        elif len(choices) < 2:
            row.status, row.reason = "invalid", "Needs at least 2 choices"

        # Correct index — must be 1..len(choices)
        ci_raw = (raw.get("correct_index") or "").strip()
        try:
            row.correct_index = int(ci_raw)
        except (TypeError, ValueError):
            row.correct_index = None

        # Points (optional; default 1)
        pts_raw = (raw.get("points") or "").strip()
        if pts_raw == "":
            row.points = 1
        else:
            try:
                row.points = max(1, int(pts_raw))
            except (TypeError, ValueError):
                row.points = -1   # sentinel → invalid

        # Explanation (optional)
        row.explanation = (raw.get("explanation") or "").strip()

        # ---- Validation ----
        if not row.question:
            row.status, row.reason = "invalid", "Question text is empty"
        elif len(choices) < 2:
            row.status, row.reason = "invalid", "Needs at least 2 choices"
        elif row.correct_index is None:
            row.status, row.reason = "invalid", "correct_index must be a number"
        elif not (1 <= row.correct_index <= len(choices)):
            row.status, row.reason = "invalid", (
                f"correct_index must be 1-{len(choices)}"
            )
        elif row.points < 1:
            row.status, row.reason = "invalid", "points must be ≥ 1"
        else:
            row.status = "ok"

        rows.append(row)

    return rows


def create_questions(quiz, rows: List[ParsedRow]) -> int:
    """
    Insert all valid rows into `quiz`. Returns the number of questions created.
    Runs in a single transaction — if any insert fails, nothing is saved.
    """
    valid = [r for r in rows if r.status == "ok"]
    if not valid:
        return 0

    with transaction.atomic():
        # Start ordering after the highest existing order for this quiz
                # Start ordering after the highest existing order for this quiz
        from django.db.models import Max
        start_order = (
            Question.objects.filter(quiz=quiz).aggregate(m=Max("order"))["m"] or 0
        )
        next_order = start_order + 1

        created = 0
        for r in valid:
            q = Question.objects.create(
                quiz=quiz,
                text=r.question,
                points=r.points,
                order=next_order,
                explanation=r.explanation,
            )
            next_order += 1
            for idx, text in enumerate(r.choices, start=1):
                Choice.objects.create(
                    question=q,
                    text=text,
                    is_correct=(idx == r.correct_index),
                    order=idx,
                )
            created += 1

    return created