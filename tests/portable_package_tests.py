"""Comprueba que el empaquetado rechaza bibliotecas de depuración."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from build_portable import is_debug_library  # noqa: E402


class DebugLibraryTests(unittest.TestCase):
    def test_debug_libraries_are_detected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("qtquickplugin.dll", "qtquickplugind.dll", "qschannelbackend.dll", "Qt6Core.dll"):
                (root / name).touch()
            for name in ("MSVCP140D.dll", "MSVCP140_1D.dll", "VCRUNTIME140D.dll", "ucrtbased.dll",
                         "Qt6Cored.dll", "qtquickplugind.dll"):
                self.assertTrue(is_debug_library(root / name), name)
            for name in ("MSVCP140.dll", "VCRUNTIME140_1.dll", "Qt6Core.dll", "qtquickplugin.dll",
                         "qschannelbackend.dll", "vcomp140.dll",
                         "Qt6Quick3D.dll", "Qt6VirtualKeyboard.dll"):
                self.assertFalse(is_debug_library(root / name), name)


if __name__ == "__main__":
    unittest.main()
