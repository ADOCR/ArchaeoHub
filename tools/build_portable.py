"""Empaqueta una distribución Windows existente y comprueba el ZIP antes de publicarlo."""
import argparse
import hashlib
from pathlib import Path
import re
import stat
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

# Bibliotecas de depuración de Microsoft y Qt (las de Qt se reconocen por su gemela): no se pueden o no se deben distribuir.
DEBUG_LIBRARY = re.compile(r"(?:(?:msvcp|vcruntime|concrt|vccorlib|vcomp)140[a-z0-9_]*d|ucrtbased)\.dll")


def is_debug_library(path):
    """Indica si una DLL es de depuración, por su nombre o por tener al lado la versión normal."""
    name = path.name.lower()
    if DEBUG_LIBRARY.fullmatch(name):
        return True
    return name.endswith("d.dll") and path.with_name(path.name[:-5] + path.suffix).is_file()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--payload", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    payload = args.payload.resolve(strict=True)
    output = args.output.absolute()
    if output.resolve().is_relative_to(payload):
        raise ValueError("Guarda el ZIP fuera de la carpeta distribuida.")
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    for name in ("ArchaeoHub.exe", "ArchaeoWorkspace.exe", "qt.conf", "platforms/qwindows.dll",
                 "sqldrivers/qsqlite.dll", "modules/coordinates/engine/data/proj.db", "LICENSE"):
        if not (payload / name).is_file():
            raise FileNotFoundError(payload / name)
    files = []
    for path in sorted(payload.rglob("*")):
        relative = path.relative_to(payload).as_posix()
        attributes = getattr(path.lstat(), "st_file_attributes", 0)
        if path.is_symlink() or attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"No se incluyen enlaces: {relative}")
        if not path.is_file():
            continue
        if relative != "modules/coordinates/engine/data/proj.db" and (
            path.suffix.lower() in {".sqlite", ".db", ".ahinv", ".pdb", ".pyc", ".gguf", ".ggml", ".onnx"}
            or path.name.lower().endswith((".sqlite-wal", ".sqlite-shm"))
        ):
            raise ValueError(f"Archivo de datos o desarrollo en la distribución: {relative}")
        if is_debug_library(path):
            raise ValueError(f"Biblioteca de depuración en la distribución: {relative}")
        files.append(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".portable-", dir=output.parent) as directory:
        staged = Path(directory) / output.name
        with ZipFile(staged, "w", compression=ZIP_DEFLATED, compresslevel=1) as archive:
            for path in files:
                archive.write(path, Path(payload.name) / path.relative_to(payload))
        with ZipFile(staged) as archive:
            damaged = archive.testzip()
            if damaged:
                raise ValueError(f"Entrada dañada en el ZIP: {damaged}")
        with staged.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        # En Windows rename publica el ZIP sin reemplazar otro archivo.
        staged.rename(output)
    with output.with_suffix(output.suffix + ".sha256").open("x", encoding="ascii") as stream:
        stream.write(f"{digest}  {output.name}\n")
    print(f"{output.name}: {len(files)} archivos, {output.stat().st_size} bytes")
    print(f"SHA-256: {digest}")


if __name__ == "__main__":
    main()
