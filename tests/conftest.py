import sys
from pathlib import Path

# Les modules testés sont des scripts, pas un paquet installé.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
