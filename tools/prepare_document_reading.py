"""Prepara explícitamente los lectores locales; la aplicación nunca ejecuta este instalador de desarrollo."""
from pathlib import Path
import argparse
import hashlib
import importlib.metadata as metadata
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import urllib.request
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DRIVER = '''# Adaptador de compilación; los archivos de Antiword se conservan sin modificaciones.
cmake_minimum_required(VERSION 3.24)
project(ArchaeoHubWordReader LANGUAGES C)
set(CMAKE_C_STANDARD 17)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded")
if(NOT ANTIWORD_SOURCE_DIR)
    set(ANTIWORD_SOURCE_DIR "${CMAKE_CURRENT_SOURCE_DIR}/source")
endif()
set(reader_sources SOURCE_LIST)
list(TRANSFORM reader_sources PREPEND "${ANTIWORD_SOURCE_DIR}/")
add_executable(antiword ${reader_sources})
target_include_directories(antiword PRIVATE "${ANTIWORD_SOURCE_DIR}")
target_compile_definitions(antiword PRIVATE NDEBUG)
if(WIN32)
    target_sources(antiword PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/antiword_getopt.c")
    target_compile_definitions(antiword PRIVATE __dos _CRT_SECURE_NO_WARNINGS)
    target_link_libraries(antiword PRIVATE user32)
else()
    target_link_libraries(antiword PRIVATE m)
endif()
'''


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def download(url, path, expected):
    path=Path(path)
    if path.is_file() and digest(path)==expected:
        return path
    if not url.startswith("https://"):
        raise ValueError("Las descargas de dependencias deben usar HTTPS.")
    temporary=path.with_name(path.name+"."+uuid.uuid4().hex+".part")
    try:
        with urllib.request.urlopen(url,timeout=45) as reply,temporary.open("xb") as output:
            if not reply.geturl().startswith("https://"):
                raise ValueError("La descarga se redirigió fuera de HTTPS.")
            total=0
            while chunk:=reply.read(1024*1024):
                total+=len(chunk)
                if total>64*1024*1024:
                    raise ValueError("La dependencia descargada excede 64 MB.")
                output.write(chunk)
        if digest(temporary)!=expected:
            raise ValueError("No coincide SHA-256 de la dependencia: "+path.name)
        os.replace(temporary,path)
    finally:
        temporary.unlink(missing_ok=True)
    return path


def unpack_source(archive, destination):
    destination=Path(destination).resolve()
    destination.mkdir()
    with zipfile.ZipFile(archive) as source:
        entries=source.infolist()
        if len(entries)>4096 or sum(e.file_size for e in entries)>128*1024*1024:
            raise ValueError("El archivo de fuentes excede el límite permitido.")
        for entry in entries:
            parts=Path(entry.filename).parts
            if not parts or Path(entry.filename).is_absolute() or ".." in parts:
                raise ValueError("Ruta no permitida dentro del archivo de fuentes.")
            # Los Makefile enlazados del paquete no se usan: el adaptador CMake sólo compila archivos regulares.
            if stat.S_ISLNK(entry.external_attr>>16):continue
            relative=Path(*parts[1:])
            target=(destination/relative).resolve()
            if not target.is_relative_to(destination):
                raise ValueError("La extracción saldría de su carpeta privada.")
            if entry.is_dir():target.mkdir(parents=True,exist_ok=True)
            else:
                target.parent.mkdir(parents=True,exist_ok=True)
                with target.open("xb") as output:output.write(source.read(entry))


def notice(specification, cache):
    path=cache/"notices"/specification["name"]
    path.parent.mkdir(exist_ok=True)
    if path.is_file() and digest(path)==specification["sha256"]:
        return path
    if "git" in specification:
        repository=cache/"giflib-repo"
        if not repository.exists():
            subprocess.run(["git","clone","--no-checkout","--depth","1",specification["git"],str(repository)],check=True)
        subprocess.run(["git","-C",str(repository),"fetch","--depth","1","origin",specification["revision"]],check=True)
        data=subprocess.run(["git","-C",str(repository),"show",specification["revision"]+":"+specification["member"]],capture_output=True,check=True).stdout
    elif "member" in specification:
        archive=download(specification["url"],cache/"jpeg-source.zip",specification["archiveSha256"])
        with zipfile.ZipFile(archive) as source:data=source.read(specification["member"])
    else:
        return download(specification["url"],path,specification["sha256"])
    if hashlib.sha256(data).hexdigest()!=specification["sha256"]:
        raise ValueError("No coincide SHA-256 del aviso: "+path.name)
    path.write_bytes(data)
    return path


def package_notices(destination, packages):
    for name in packages:
        distribution=metadata.distribution(name)
        for file in distribution.files or []:
            if not any(part in str(file).lower() for part in ("license","copying","copyright","notice")):
                continue
            source=Path(distribution.locate_file(file))
            if not source.is_file() or source.stat().st_size>4*1024*1024:
                continue
            parts=Path(file).parts
            if Path(file).is_absolute() or ".." in parts:
                continue
            target=destination/name/Path(file)
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(source,target)


def prepare(destination, cache, cmake):
    destination=Path(destination).resolve();cache=Path(cache).resolve()
    if destination.exists():
        raise ValueError("El destino ya existe. Selecciona una carpeta nueva; no se reemplazará un runtime anterior.")
    if destination==cache or cache.is_relative_to(destination):
        raise ValueError("El destino no debe contener la caché de compilación.")
    specification=json.loads((ROOT/"resources/document-reading-runtime.json").read_text(encoding="utf-8"))
    for name,version in specification["packages"].items():
        if metadata.version(name)!=version:
            raise ValueError("Instala las versiones de requirements-reading.txt en el entorno de desarrollo.")
    cache.mkdir(parents=True,exist_ok=True)
    archive=download(specification["antiword"]["url"],cache/"antiword-source.zip",specification["antiword"]["sha256"])
    source=cache/"antiword-source"
    if not source.exists():unpack_source(archive,source)
    makefile=(source/"Makefile.Linux").read_text()
    objects=re.search(r"(?s)OBJS\s*=\\(.*?)\n\n",makefile).group(1)
    sources=[name+".c" for name in re.findall(r"\b([a-z0-9_]+)\.o",objects)]
    if not sources or not all((source/name).is_file() for name in sources):
        raise ValueError("La lista de fuentes del lector Word no es compatible.")
    driver=cache/"antiword-driver";driver.mkdir(exist_ok=True)
    cmake_source=DRIVER.replace("SOURCE_LIST"," ".join(sources))
    (driver/"CMakeLists.txt").write_text(cmake_source,encoding="utf-8")
    shutil.copy2(ROOT/"tools/native/antiword_getopt.c",driver/"antiword_getopt.c")
    build=cache/"antiword-build"
    command=[str(cmake),"-S",str(driver),"-B",str(build),"-DANTIWORD_SOURCE_DIR="+source.as_posix(),"-DCMAKE_BUILD_TYPE=Release"]
    if os.name=="nt":command += ["-A","x64"]
    subprocess.run(command,check=True)
    subprocess.run([str(cmake),"--build",str(build),"--config","Release","--parallel","2"],check=True)
    executable=next((p for p in (build/"Release/antiword.exe",build/"antiword.exe",build/"antiword") if p.is_file()),None)
    if not executable:raise ValueError("No se generó el lector Word.")
    stage=Path(tempfile.mkdtemp(prefix="reading-",dir=cache))
    try:
        (stage/"antiword/Resources").mkdir(parents=True)
        shutil.copy2(executable,stage/"antiword"/executable.name)
        shutil.copy2(source/"Resources/UTF-8.txt",stage/"antiword/Resources/UTF-8.txt")
        licenses=stage/"licenses";licenses.mkdir()
        shutil.copy2(source/"LICENSE",licenses/"antiword-GPL-2.0.txt")
        shutil.copy2(ROOT/"LICENSE",licenses/"ArchaeoHub-MIT.txt")
        with zipfile.ZipFile(stage/"antiword/corresponding-source.zip","w",zipfile.ZIP_DEFLATED) as bundle:
            for name in sources+[p.name for p in source.glob("*.h")]+["LICENSE","README.md","Resources/UTF-8.txt"]:
                bundle.write(source/name,"source/"+name)
            bundle.writestr("CMakeLists.txt",cmake_source)
            bundle.write(driver/"antiword_getopt.c","antiword_getopt.c")
            bundle.write(ROOT/"LICENSE","ArchaeoHub-MIT.txt")
            bundle.writestr("BUILDING.txt","Fuentes de Antiword sin modificar. Adaptador getopt y CMake propios de ArchaeoHub.\ncmake -S . -B build -DCMAKE_BUILD_TYPE=Release\ncmake --build build --config Release\nNo se utiliza el getopt de Borland. El ejecutable separado está bajo GPL-2.0-or-later.\n")
        tessdata=stage/"tessdata";tessdata.mkdir()
        for name,sha in specification["tessdata"]["files"].items():
            cached=download("https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/"+specification["tessdata"]["revision"]+"/"+name,cache/("tessdata-"+name),sha)
            shutil.copy2(cached,tessdata/name)
        shutil.copy2(tessdata/"LICENSE",licenses/"tessdata-Apache-2.0.txt")
        for entry in specification["notices"]:shutil.copy2(notice(entry,cache),licenses/entry["name"])
        package_notices(licenses,["pypdfium2","tesserocr","Pillow","pypdf"])
        (licenses/"ABOUT.txt").write_text("OCR: Tesseract mediante tesserocr; páginas PDF mediante PDFium/pypdfium2.\nWord binario: Antiword, ejecutable separado GPL-2.0-or-later, con su código fuente correspondiente en antiword/corresponding-source.zip.\nEl código propio del Hub mantiene MIT; no relicencia bibliotecas ni modelos ajenos.\nThis software is based in part on the work of the Independent JPEG Group.\n",encoding="utf-8")
        origin={"schemaVersion":1,"specification":specification,"files":{p.relative_to(stage).as_posix():digest(p) for p in sorted(stage.rglob("*")) if p.is_file()}}
        (stage/"ORIGIN.json").write_text(json.dumps(origin,indent=2)+"\n",encoding="utf-8")
        destination.parent.mkdir(parents=True,exist_ok=True)
        stage.rename(destination)
    finally:
        if stage.exists() and stage.resolve().parent==cache and stage.name.startswith("reading-"):
            shutil.rmtree(stage)
    return destination


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination",type=Path,default=ROOT/".local/document-runtime")
    parser.add_argument("--cache",type=Path,default=ROOT/".local/document-sdk")
    parser.add_argument("--cmake",default=shutil.which("cmake"))
    args=parser.parse_args()
    if not args.cmake:raise ValueError("Indica --cmake o añade CMake al PATH de desarrollo.")
    print(prepare(args.destination,args.cache,args.cmake))


if __name__=="__main__":main()
