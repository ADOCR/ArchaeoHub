"""Prepara GDAL y sus dependencias en un motor independiente, sin instalar programas."""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--data", type=Path)
    parser.add_argument("--library", default="gdal313.dll")
    args = parser.parse_args()
    source = args.bin.resolve()
    if Path(args.library).name != args.library:
        raise ValueError("El nombre de la biblioteca debe ser un nombre de archivo.")
    library = source / args.library
    if not library.is_file():
        raise FileNotFoundError(library)
    target = args.destination.resolve()
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy2(library, target / library.name)
    executables = ("ogr2ogr.exe", "ogrinfo.exe")
    for executable in executables:
        shutil.copy2(source / executable, target / executable)
    subprocess.run([sys.executable, str(Path(__file__).with_name("copy_pe_dependencies.py")), str(target), str(source)], check=True)
    if args.data:
        data = args.data.resolve()
        if not data.is_dir():
            raise FileNotFoundError(data)
        shutil.copytree(data, target / "data", dirs_exist_ok=True)
    manifest = {p.relative_to(target).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(target.rglob("*")) if p.is_file() and p.name != "runtime-manifest.json"}
    (target / "runtime-manifest.json").write_text(json.dumps({"library": library.name, "executables": executables, "files": manifest}, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"files": len(manifest), "destination": str(target)}))


if __name__ == "__main__":
    main()
