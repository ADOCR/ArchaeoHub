"""Empaqueta el lector local en una generación nueva, conservando binarios de entregas anteriores."""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import uuid

ROOT=Path(__file__).resolve().parents[1]


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def verify_runtime(runtime):
    runtime=Path(runtime)
    origin=json.loads((runtime/"ORIGIN.json").read_text(encoding="utf-8"))
    for relative,expected in origin["files"].items():
        path=(runtime/relative).resolve()
        if not path.is_relative_to(runtime.resolve()) or not path.is_file() or digest(path)!=expected:
            raise ValueError("El runtime documental cambió: "+relative)
    if not (runtime/"antiword/corresponding-source.zip").is_file():
        raise ValueError("Faltan las fuentes correspondientes del lector Word separado.")
    return origin


def install_generation(staged, destination, build_root):
    """Renombra directorios; nunca escribe sobre archivos que podrían estar enlazados a una entrega."""
    destination=Path(destination).absolute();build_root=Path(build_root).resolve();staged=Path(staged)
    if not destination.resolve().is_relative_to(build_root) or destination.resolve()==build_root or destination.is_symlink():
        raise ValueError("El motor debe prepararse dentro de build, sin enlaces de directorio.")
    destination.parent.mkdir(parents=True,exist_ok=True)
    previous=None
    if destination.exists():
        previous=destination.with_name(destination.name+"-previous-"+uuid.uuid4().hex[:12])
        destination.rename(previous)
    try:
        staged.rename(destination)
    except BaseException:
        if previous is not None and not destination.exists():previous.rename(destination)
        raise
    return previous


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reading-runtime",type=Path,default=ROOT/".local/document-runtime")
    parser.add_argument("--destination",type=Path,default=ROOT/"build/modules/documents/engine")
    args=parser.parse_args()
    runtime_origin=verify_runtime(args.reading_runtime)
    sources=sorted((ROOT/"modules/documents").glob("*.py"))
    source_hashes={p.name:digest(p) for p in sources}
    build_root=ROOT/"build";build_root.mkdir(exist_ok=True)
    temporary=Path(tempfile.mkdtemp(prefix="document-generation-",dir=build_root))
    try:
        command=[sys.executable,"-m","PyInstaller","--noconfirm","--onedir","--console","--name","DocumentWorker",
                 "--contents-directory","_internal","--distpath",str(temporary/"freeze"),"--workpath",str(temporary/"work"),
                 "--specpath",str(temporary/"spec"),"--collect-all","tesserocr","--collect-all","pypdfium2","--collect-all","pypdfium2_raw"]
        for name in ("numpy","pandas","cryptography","Crypto"):command += ["--exclude-module",name]
        command.append(str(ROOT/"modules/documents/document_worker.py"))
        subprocess.run(command,check=True,cwd=ROOT)
        staged=temporary/"freeze/DocumentWorker"
        shutil.copytree(args.reading_runtime,staged/"reading")
        if verify_runtime(staged/"reading")!=runtime_origin:
            raise ValueError("El runtime cambió mientras se copiaba.")
        if source_hashes!={p.name:digest(p) for p in sources}:
            raise ValueError("Las fuentes cambiaron durante el empaquetado. Repite la compilación.")
        (staged/"ORIGIN.json").write_text(json.dumps({"schemaVersion":1,"sources":source_hashes,
            "readingRuntimeSha256":digest(staged/"reading/ORIGIN.json"),"purpose":"Bundled local document reader, OCR and grounded analysis"},indent=2)+"\n",encoding="utf-8")
        previous=install_generation(staged,args.destination,build_root)
        print(json.dumps({"engine":str(args.destination),"previousGeneration":str(previous) if previous else None}))
    finally:
        if temporary.exists() and temporary.resolve().parent==build_root.resolve() and temporary.name.startswith("document-generation-"):
            shutil.rmtree(temporary)


if __name__=="__main__":main()
