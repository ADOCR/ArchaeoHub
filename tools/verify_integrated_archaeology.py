"""Comprueba las vistas integradas del Hub con datos sintéticos y sin mostrar ventanas."""
import argparse
import json
import os
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    executable = args.exe.resolve(strict=True)
    output = args.output.absolute()
    if output.exists() and any(output.iterdir()):
        raise FileExistsError("Selecciona una carpeta de prueba nueva.")
    output.mkdir(parents=True, exist_ok=True)
    environment = dict(os.environ)
    for key in ("QT_PLUGIN_PATH", "QML2_IMPORT_PATH", "ARCHAEOHUB_PROJ_LIBRARY", "ARCHAEOHUB_PROJ_DATA",
                "ARCHAEOHUB_OGR2OGR", "ARCHAEOHUB_OGRINFO", "ARCHAEOHUB_GDAL_LIBRARY", "PROJ_LIB", "PROJ_DATA",
                "GDAL_DATA", "GDAL_DRIVER_PATH"):
        environment.pop(key, None)
    system = Path(os.environ["WINDIR"])
    environment.update(PATH=str(system / "System32") + ";" + str(system), QT_QPA_PLATFORM="offscreen",
                       QT_QUICK_BACKEND="software", QT_QPA_FONTDIR=str(system / "Fonts"),
                       PROJ_NETWORK="OFF", TEMP=str(output), TMP=str(output))
    cases = {
        "home": [],
        "records": ["--archaeology-demo"],
        "map": ["--archaeology-demo", "--archaeology-tab", "1"],
        "tasks": ["--archaeology-demo", "--archaeology-tab", "2"],
        "editor": ["--archaeology-demo", "--archaeology-editor"],
        "compact": ["--archaeology-demo", "--width", "960", "--height", "680"],
    }
    results = {}
    for name, options in cases.items():
        report_path = output / f"{name}.json"
        command = [str(executable), "--smoke-test", "--data-dir", str(output / (name + "-profile")),
                   "--report", str(report_path), "--screenshot", str(output / f"{name}.png"), *options]
        result = subprocess.run(command, cwd=executable.parent, env=environment, capture_output=True,
                                timeout=120, creationflags=subprocess.CREATE_NO_WINDOW)
        report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {"ok": False}
        passed = result.returncode == 0 and report.get("ok") is True and not report.get("qmlWarnings")
        if name != "home":
            state = report.get("archaeology", {})
            passed = passed and report.get("route") == "archaeology" and state.get("records") == 2 and state.get("tasks") == 1
        results[name] = {"passed": passed, "exitCode": result.returncode, "report": report}
        print(f"{name}: {'OK' if passed else 'FALLO'}", flush=True)
        if not passed:
            print(json.dumps(report, ensure_ascii=False), flush=True)
            print(result.stderr.decode("utf-8", errors="replace")[-3000:], flush=True)
            break
    (output / "summary.json").write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0 if len(results) == len(cases) and all(result["passed"] for result in results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
