"""Reúne avisos exactos de terceros del código y del runtime del paquete indicado."""
from pathlib import Path
import argparse
root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--payload',type=Path)
args=parser.parse_args()
text=(root/'packaging/windows/THIRD_PARTY_NOTICE.txt').read_text(encoding='utf-8')
folders=[root/'resources/licenses']
if args.payload:
    runtime=args.payload/'modules/documents/engine/reading/licenses'
    if not runtime.is_dir():raise ValueError('Faltan los avisos del lector incluido en el paquete.')
    folders.append(runtime)
for folder in folders:
    for path in sorted(folder.rglob('*')):
        if path.is_file():
            text+='\n\n'+'='*70+'\n'+path.relative_to(folder).as_posix()+'\n'+'='*70+'\n'
            text+=path.read_text(encoding='utf-8-sig',errors='replace')
target=root/'.local/installer-build/third-party-notice.txt';target.parent.mkdir(parents=True,exist_ok=True)
target.write_text(text,encoding='utf-8-sig');print(target)
