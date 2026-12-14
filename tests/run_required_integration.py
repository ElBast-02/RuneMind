"""Run an integration suite that must execute when requested by CI."""

import sys
import unittest
from pathlib import Path


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    suite = unittest.defaultTestLoader.discover(str(root / "tests"), pattern=sys.argv[1])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.testsRun or result.skipped:
        sys.exit("Required integration coverage did not execute. Check the test configuration and skip reasons above.")
    sys.exit(0 if result.wasSuccessful() else 1)
