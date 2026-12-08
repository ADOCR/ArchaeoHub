"""Empaqueta openpyxl como un auxiliar XLSX independiente que se carga al utilizarlo."""
from pathlib import Path
import json
import subprocess
import sys

from build_document_engine import digest, install_generation

root = Path(__file__).resolve().parents[1]
source = root / "modules/coordinates/spreadsheet_worker.py"
distribution = root / "build/spreadsheet-freeze"
work = root / ".local/spreadsheet-freeze"
command = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--onedir", "--console",
           "--name", "SpreadsheetWorker", "--contents-directory", "_internal",
           "--distpath", str(distribution), "--workpath", str(work / "work"), "--specpath", str(work),
           "--exclude-module", "numpy", "--exclude-module", "pandas", "--exclude-module", "PIL", str(source)]
subprocess.run(command, check=True, cwd=root)
staged = distribution / "SpreadsheetWorker"
origin = {"sources": {source.relative_to(root).as_posix(): digest(source)}, "python": sys.version}
(staged / "BUILD_ORIGIN.json").write_text(json.dumps(origin, indent=2) + "\n", encoding="utf-8")
install_generation(staged, root / "build/modules/coordinates/spreadsheets", root / "build")
