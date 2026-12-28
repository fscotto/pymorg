# PyInstaller runtime hook: makes libmagic use the database packed in the executable
import os
import sys

os.environ["MAGIC"] = os.path.join(sys._MEIPASS, "magic.mgc")
