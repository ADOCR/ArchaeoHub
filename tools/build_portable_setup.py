"""Compila el instalador alternativo de Windows y adjunta el ZIP portable verificado."""
import argparse
import hashlib
import os
import re
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
from zipfile import ZipFile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    version = re.search(r"project\(ArchaeologyWorkbench VERSION (\d+\.\d+\.\d+)", (root / "CMakeLists.txt").read_text(encoding="utf-8")).group(1)
    payload = args.zip.resolve(strict=True)
    output = args.output.absolute()
    checksum = output.with_suffix(output.suffix + ".sha256")
    if output.exists() or checksum.exists():
        raise FileExistsError(output)
    with ZipFile(payload) as archive:
        for name in ("ArchaeoWorkspace.exe", "ArchaeoHub.exe", "qt.conf", "Qt6Core.dll"):
            archive.getinfo(f"ArchaeoHub-{version}/{name}")
    with payload.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").digest()
    expected = payload.with_suffix(payload.suffix + ".sha256").read_text(encoding="ascii").split()[0]
    if digest.hex() != expected.lower():
        raise ValueError("El ZIP portable no coincide con su suma de comprobación.")
    source = root / "packaging/windows"
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".setup-", dir=output.parent) as work:
        program = Path(work) / "setup-stub.exe"
        staged = Path(work) / output.name
        generated_source = Path(work) / "PortableSetup.cs"
        generated_manifest = Path(work) / "PortableSetup.manifest"
        generated_source.write_text((source / "PortableSetup.cs").read_text(encoding="utf-8").replace("@@VERSION@@", version), encoding="utf-8-sig")
        generated_manifest.write_text((source / "PortableSetup.manifest").read_text(encoding="utf-8").replace("0.7.0.0", version + ".0"), encoding="utf-8")
        subprocess.run([
            str(compiler), "/nologo", "/target:winexe", "/platform:x64", "/optimize+", "/codepage:65001",
            f"/out:{program}", f"/win32manifest:{generated_manifest}", f"/win32icon:{root / 'resources/app.ico'}",
            "/reference:System.Windows.Forms.dll", "/reference:System.Drawing.dll",
            "/reference:System.IO.Compression.dll", "/reference:Microsoft.CSharp.dll",
            str(generated_source),
        ], check=True, creationflags=subprocess.CREATE_NO_WINDOW)
        with staged.open("xb") as result, program.open("rb") as binary, payload.open("rb") as data:
            shutil.copyfileobj(binary, result, 1024 * 1024)
            offset = result.tell()
            shutil.copyfileobj(data, result, 1024 * 1024)
            result.write(struct.pack("<8sqq32s", b"AHSETUP1", offset, result.tell() - offset, digest))
        with staged.open("rb") as stream:
            final_digest = hashlib.file_digest(stream, "sha256").hexdigest()
        staged.rename(output)
    with checksum.open("x", encoding="ascii") as stream:
        stream.write(f"{final_digest}  {output.name}\n")
    print(f"{output.name}: {output.stat().st_size} bytes, SHA-256 {final_digest}")


if __name__ == "__main__":
    main()
