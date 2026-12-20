"""Sales workflows for a fictional HR software vendor."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SQL = ROOT / "sql"
TODAY = "2026-12-20"  # Fixed snapshot date makes the walkthrough reproducible.
