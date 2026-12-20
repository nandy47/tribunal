# Advocate output format

Return only one JSON object, with no text before or after it. Do not use markdown code fences. Use exactly this schema:

```json
{
  "position": "One sentence: was the killing justified, and why.",
  "points": ["point 1", "point 2", "point 3"],
  "strongest_point_against": {"objection": "...", "answer": "..."},
  "doubt": "One unclear fact or what-if that could change the outcome.",
  "closing": "120 words or fewer."
}
```

Rules:

- `position`: one sentence that says whether the killing was justified, and why.
- `points`: exactly three points, each backed by facts from the charge sheet.
- `strongest_point_against`: state the strongest point against you fairly in `objection`, then answer it in `answer`.
- `doubt`: name one unclear fact, or one "what if", that could change the outcome.
- `closing`: 120 words or fewer. Argue your side and leave the verdict to the judges.
- Every field must be non-empty.
