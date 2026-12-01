"""Pruebas sintéticas de identidad y precisión para importación arqueológica XLSX."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("archaeology_spreadsheet", ROOT / "modules/coordinates/spreadsheet_worker.py")
WORKER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(WORKER)


class ArchaeologySpreadsheetTests(unittest.TestCase):
    def test_text_and_zero_padded_ids_survive_and_formula_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "synthetic.xlsx"
            workbook = Workbook()
            sheet = workbook.active
            sheet.append(["pozo", "cantidad"])
            sheet.append(["0007", 0])
            sheet.append([8, None])
            sheet["A3"].number_format = "0000"
            sheet.append(["0009", "=1+1"])
            sheet.append([1234567890123456, 1])
            workbook.save(path)
            workbook.close()
            result = WORKER.dispatch({"schemaVersion": 1, "op": "readArchaeologySpreadsheet", "path": str(path)})
            self.assertEqual(result["rows"][0]["pozo"], "0007")
            self.assertEqual(result["rows"][0]["cantidad"], "0")
            self.assertEqual(result["rows"][1]["pozo"], "0008")
            self.assertEqual(result["rows"][1]["cantidad"], "")
            self.assertIn("__importError", result["rows"][2])
            self.assertIn("__importError", result["rows"][3])
            self.assertEqual(result["rows"][1]["__cells"]["pozo"]["value"], 8)


if __name__ == "__main__":
    unittest.main()
