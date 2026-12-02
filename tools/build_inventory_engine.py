"""Empaqueta el dominio aislado de inventario SQLite/openpyxl con las dependencias existentes."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys
import shutil
import tempfile
from importlib.metadata import distribution
from build_document_engine import install_generation

root=Path(__file__).resolve().parents[1]
build=root/'build';build.mkdir(exist_ok=True)
temporary=Path(tempfile.mkdtemp(prefix='inventory-generation-',dir=build))
try:
    sources={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (root/'modules/inventory').glob('*.py')}
    subprocess.run([sys.executable,'-m','PyInstaller','--noconfirm','--onedir','--console','--name','InventoryWorker','--contents-directory','_internal','--distpath',str(temporary/'freeze'),'--workpath',str(temporary/'work'),'--specpath',str(temporary/'spec'),'--exclude-module','numpy','--exclude-module','pandas','--exclude-module','tkinter','--hidden-import','qrcode','--collect-all','pillow_heif',str(root/'modules/inventory/inventory_worker.py')],check=True,cwd=root)
    staged=temporary/'freeze/InventoryWorker'
    if sources!={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (root/'modules/inventory').glob('*.py')}:
        raise ValueError('Las fuentes de inventario cambiaron durante el empaquetado.')
    notices=[];versions={}
    for name in ('qrcode','pillow-heif'):
        package=distribution(name);versions[name]=package.version;found=[]
        for relative in package.files or []:
            if '.dist-info/' in relative.as_posix() and any(s in relative.name.lower() for s in ('license','copying')):
                source=Path(package.locate_file(relative))
                if source.is_file():
                    target=staged/'licenses'/name/source.name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target);found.append(target.relative_to(staged).as_posix())
        if not found:raise ValueError('Falta la licencia de '+name+'.')
        notices+=found
    (staged/'ORIGIN.json').write_text(json.dumps({'sources':sources,'qrcode':versions['qrcode'],'pillowHeif':versions['pillow-heif'],'notices':notices},indent=2)+'\n',encoding='utf-8')
    previous=install_generation(staged,build/'modules/inventory/engine',build)
    print(json.dumps({'engine':str(build/'modules/inventory/engine'),'previousGeneration':str(previous)}))
finally:
    if temporary.exists() and temporary.resolve().parent==build.resolve() and temporary.name.startswith('inventory-generation-'):
        shutil.rmtree(temporary)
