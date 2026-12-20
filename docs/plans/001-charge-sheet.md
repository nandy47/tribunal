# Plan 001: charge sheet for TRB-JS-001

## Task

Create `cases/trb-js-001.json`, the bundled charge sheet for case TRB-JS-001, in the format defined in `docs/spec.md` section 5. The source is `source/asset-pack.md` (Assets 01–05 and the case record table).

## Plan

1. Create `cases/trb-js-001.json` with:
   - `case_id`, `title`, `source`, `defendant`, `act`, `question`, `allowed_verdicts`, `type_of_judgment`
   - `agreed_facts`: 8 strings, one per paragraph of the "Agreed factual record"
   - `open_questions`: 6 objects (`Urgency`, `Necessity`, `Authority`, `Motive`, `Proportion`, `Responsibility`)
   - `note_to_judges`
   - `evidence_rules`: 5 rules plus the closing "exercise leader" sentence
   - `excluded_evidence`: 4 items
   - `advocates`: 4 profiles (Jon, Tyrion, Daenerys, Grey Worm) with every field from section 5
   - No judge profiles.
2. Verify the file parses with `python3 -c "import json; json.load(open('cases/trb-js-001.json'))"`.

## Approved decisions

1. **Wording:** asset-pack text for content; section 5 for format. Where section 5's example differs (`source`, `act`, `question`, `type_of_judgment`), the asset pack wording is used.
2. **`deceased`:** omitted. The `act` field already names Daenerys, and section 5 has no `deceased` field.
3. **`excluded_evidence`:** four items — `"events that appear only in the novels"`, `"interviews with actors or writers"`, `"fan theories"`, `"modern criminal law"`. The sentence "The exercise leader may allow any of these by saying so clearly." is kept as the last string in `evidence_rules`.
4. **Advocate ids:** `"jon"`, `"tyrion"`, `"daenerys"`, `"grey-worm"`.
5. **`side`:** the spec's values exactly — `"defence"` and `"prosecution"` (lowercase, British spelling), even though the asset pack says "Defense".
6. **`label`:** the subtitle after "·". **`speaks_for`:** `"himself"`, `"Jon"`, `"herself"`, `"Daenerys"`.
