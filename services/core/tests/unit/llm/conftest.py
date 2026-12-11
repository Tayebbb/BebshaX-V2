import sys
from pathlib import Path

# services/core on the path until the project packaging (INF-01) exists.
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
