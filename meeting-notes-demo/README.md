# Project 1: Meeting Notes → Clean JSON (Level 1 — One Request)

Turn messy meeting notes into strict, parser-ready JSON with **one headless Claude Haiku call** and **zero tools enabled** (`--tools=""`).

## Files
- `notes.txt` — Raw 6-line team sync transcript
- `form.json` — Strict JSON Schema contract requiring `actions[]` (`owner`, `task`, `due_date`) and `open_questions[]`

## Run (Windows PowerShell 5.1)
```powershell
$schema = (Get-Content .\form.json -Raw) -replace '\s+',' ' -replace '"','\"'

Get-Content .\notes.txt -Raw | claude `
  -p "Extract action items and open questions from these notes." `
  --model haiku `
  --tools="" `
  --output-format json `
  --json-schema $schema > result.json
```

## Live Benchmark
- **Model:** Claude Haiku (`--tools=""`)
- **Result:** 4 structured action items + 1 open question
- **Verified Cost:** ~$0.022 per run
