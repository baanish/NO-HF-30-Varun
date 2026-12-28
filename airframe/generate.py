import subprocess
import sys
from pathlib import Path

folder = Path(__file__).parent
for step in ("shape", "build", "contact", "clearance", "proxies", "unwrap", "structure", "equipment", "airbrakes", "fuel_tank", "panels", "damage", "distance", "canopy"):
    subprocess.run([sys.executable, folder / f"{step}.py"], check=True)
