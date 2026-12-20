<!-- {{allowed_verdicts}} is filled from the charge sheet's allowed_verdicts by app/prompts.py. HTML comments are stripped before sending. -->

# Judge output format

Return only one JSON object, with no text before or after it. Do not use markdown code fences. Use exactly this schema:

```json
{
  "verdict": "<exactly one of: {{allowed_verdicts}}>",
  "main_principle": "...",
  "reasons": ["reason 1", "reason 2"],
  "strongest_objection": {"objection": "...", "answer": "..."},
  "doubt": "The assumption that would most likely flip the verdict."
}
```

Rules:

- `verdict`: exactly one of {{allowed_verdicts}}, and nothing else.
- `main_principle`: name the principle from your profile that matters most to your decision.
- `reasons`: at least two, each based on facts.
- `strongest_objection`: state the strongest objection fairly in `objection`, then answer it in `answer`.
- `doubt`: name the assumption that would most likely flip your verdict if it were wrong.
- Every field must be non-empty.
