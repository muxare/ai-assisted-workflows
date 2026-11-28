"""Put the plugin's lib/ on sys.path and refuse old Pythons with a readable message."""
import sys
from pathlib import Path

if sys.version_info < (3, 11):
    sys.stderr.write("crossroads needs Python 3.11 or later; this is %s\n" % sys.version.split()[0])
    sys.exit(3)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
