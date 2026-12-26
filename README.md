# HarvestIQ, Release 1.0

Mustard seed procurement analytics.

## Setup (Windows PowerShell, Python 3.11+)

    py -m venv .venv
    .venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    python check_env.py
    pytest

On macOS/Linux use `python3 -m venv .venv` and `source .venv/bin/activate`.

## Folders

- `data/client/`: the twelve client files. Local only, never committed.
- `data/public/raw/`: Agmarknet downloads, exactly as downloaded.
- `src/harvestiq/`: pipeline code.
- `tests/`: automated tests.
- `docs/`: decision log and, later, design document and data quality note.

## Rules

- This repository is public. No client files, farmer names, phone numbers or project PDFs.
- Never edit raw files by hand.
- Work on a branch and open a pull request. Another member reviews it.
