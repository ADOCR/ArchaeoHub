"""Arranque local del motor PDF; --setup instala dependencias explícitamente en un entorno propio."""
from pathlib import Path
import argparse
import json
import os
import subprocess
import sys
import venv
ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--setup',action='store_true',help='Descarga e instala sólo dependencias, nunca documentos')
    parser.add_argument('--store',type=Path,default=Path.home()/'Documents/ArchaeoHub-PDF')
    parser.add_argument('--request',type=Path,help='Solicitud JSON, por ejemplo op=pdf.import y paths=[...]')
    args=parser.parse_args()
    if args.setup:
        target=ROOT/'.local/pdf-environment'
        venv.EnvBuilder(with_pip=True).create(target)
        python=target/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
        print('Preparando pypdf, Pillow y PDFium en un entorno local. No se transmite ningún documento.',flush=True)
        subprocess.run([str(python),'-m','pip','install','pypdf==6.13.3','Pillow==12.3.0','pypdfium2==5.14.0'],check=True)
        command=[str(python),str(Path(__file__).resolve()),'--store',str(args.store)]
        if args.request:command+=['--request',str(args.request)]
        return subprocess.run(command,check=False).returncode
    sys.path.insert(0,str(ROOT/'modules/documents'))
    try:
        from pdf_workbench import dispatch
    except ImportError:
        parser.error('Prepara primero el entorno con --setup o utiliza el motor incluido en ArchaeoHub.')
    try:
        from document_process import protect_worker
        protection=protect_worker()
        request=json.loads(args.request.read_text(encoding='utf-8-sig')) if args.request else {'op':'pdf.status'}
        request['schemaVersion']=1;request['store']=str(args.store)
        result=dispatch(request,lambda **value:print(json.dumps({'type':'progress',**value},ensure_ascii=False),flush=True))
        print(json.dumps({'ok':True,**result},ensure_ascii=False,indent=2));return 0
    except Exception as error:
        print(json.dumps({'ok':False,'error':str(error)},ensure_ascii=False));return 1

if __name__=='__main__':sys.exit(main())
