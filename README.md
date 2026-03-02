# COMPASS 2.0 Streamlit Prototype

## Run

```bash
cd compass2
export OPENAI_API_KEY=your_api_key_here
streamlit run app.py
```

## What is implemented

- JSON policy/rule engine from `data/PA_Code_2026.json`
- RAG legal context from `data/PA_Code_Title_55.json` (local vector retrieval)
- GPT API integration via deployment environment variable `OPENAI_API_KEY` for policy reasoning + multimodal document review
- Semantic activity parser with:
  - entity extraction (`activity_type`, `duration_hours`, `institution`)
  - qualifying classification
  - confidence score + `FLAG_FOR_HUMAN_REVIEW` fallback when `< 0.85`
- Visual compliance validator prototype for uploaded JPG/PNG/PDF plus optional OCR text input
- Digital Vault persistence (`digital_vault.json`) with:
  - metadata mapping from parsed document fields
  - New Application auto-fill trigger
  - expiration-date reminders
- Dynamic dashboard:
  - progress bar (`Current_Hours / 80`)
  - status indicator `[Green/Yellow/Red]`
  - simple benefits-cliff linear simulation
- Guardrails:
  - every AI decision includes `legal_basis` and `legal_ref`
  - interface displays CAO human final-authority disclaimer

## Notes

- OCR is mocked in this prototype via regex extraction from provided text and filename context.
- API key is not collected in UI; set `OPENAI_API_KEY` in deployment/runtime environment.
- Legal citations are sample placeholders and should be verified by policy counsel before production use.
