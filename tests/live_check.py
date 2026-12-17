"""Manual network smoke check; not collected by pytest."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from blackout_watch.provider import fetch_snapshot

snapshot = fetch_snapshot()
print("Source:", snapshot.source_url)
print("Dates:", sorted({str(day.date) for day in snapshot.days}))
print("Queues:", snapshot.queues)
