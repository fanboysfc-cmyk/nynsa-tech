# NYNSA TECH Platform

The canonical implementation workspace for the NYNSA TECH modular monolith.

## Start locally

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[test]"
python -m uvicorn backend.app:app --reload --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`.

## Safety

- Development state is isolated and in-memory.
- Supabase integration is an adapter boundary, not a claim about legacy tables.
- Production migrations are deliberately not included.
- Groq and payment providers require explicit credentials and are never called from the frontend.

