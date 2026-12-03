# Pitch (device C)

| File | What it is |
|---|---|
| `slides_template.md` | The slides. Edit this file. Every figure is a `{{key}}` placeholder; typed-in digits are rejected. |
| `pitch_numbers.py` | Computes every figure from the app (`app/model.py`, default sidebar settings) and fills the template. |
| `slides.md` | Generated slides ([Marp](https://marp.app/) Markdown). Do not edit by hand. |
| `NUMBERS.md`, `numbers.json` | Where each number comes from (generated). |

```bash
python pitch/pitch_numbers.py      # after any data change, after labelling, and on the integrated app before presenting
```

To present, open `slides.md` with the Marp extension for VS Code, or export it with Marp CLI (needs Node.js):
`npx @marp-team/marp-cli@latest pitch/slides.md --pptx` (or `--pdf`).

Rules (from `docs/TEAM_PLAN.md` and `CLAUDE.md`):
- Take numbers only from the integrated or deployed app.
- Label third-party data as such.
- Keep farm MW separate from rooftop potential.
- Put no imagery screenshots in the pitch unless the imagery's licence allows it.
