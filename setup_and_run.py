"""Install core dependencies and launch MPLAD AI Guardian."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent
subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", str(ROOT / "requirements.txt")])
subprocess.call([sys.executable, "-m", "streamlit", "run", "app.py"], cwd=ROOT)
