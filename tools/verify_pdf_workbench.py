"""Aceptación del espacio PDF y OCR empaquetado con archivos sintéticos y perfiles independientes."""
from pathlib import Path
import argparse,hashlib,json,os,subprocess,sys
parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--payload',type=Path,required=True);parser.add_argument('--workdir',type=Path,required=True);parser.add_argument('--legacy-fixture',type=Path)
args=parser.parse_args();root=args.workdir.resolve()
if root.exists() and any(root.iterdir()):raise ValueError('Usa una carpeta nueva para la verificación.')
root.mkdir(parents=True,exist_ok=True);payload=args.payload.resolve();exe=payload/'ArchaeoHub.exe';worker=payload/'modules/documents/engine/DocumentWorker.exe'
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tests'))
from document_worker_tests import create_pdf,create_docx
from pdf_store import safe_name
source=root/'Fuentes sintéticas';source.mkdir();pdf=source/('Informe-'+('nombre-largo-'*9)+'.pdf');create_pdf(pdf,'Synthetic field report: 14 fragments in pit 7.');word=source/'Word.docx';create_docx(word)
from PIL import Image,ImageDraw,ImageFont
image=Image.new('RGB',(1400,500),'white');draw=ImageDraw.Draw(image);font=ImageFont.truetype('arial.ttf',52);draw.text((70,100),'INVENTARIO DE PRUEBA',fill='black',font=font);draw.text((70,200),'Fragmentos ceramicos',fill='black',font=font);scan=source/'Escaneo.pdf';image.save(scan,format='PDF');image.close()
paths=[pdf,word,scan]
if args.legacy_fixture:paths.append(args.legacy_fixture.resolve())
hashes={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
env={key:os.environ[key] for key in ('SystemRoot','WINDIR','TEMP','TMP','USERPROFILE','LOCALAPPDATA','APPDATA','COMSPEC','PROGRAMFILES','PROGRAMFILES(X86)') if key in os.environ};env['PATH']=os.environ['SystemRoot']+';'+os.environ['SystemRoot']+'/System32'
profile=root/'Perfil independiente'

def run(name,action,values):
    request=root/(name+'-request.json');request.write_text(json.dumps({'action':action,'values':values}),encoding='utf-8');report=root/(name+'.json')
    result=subprocess.run([str(exe),'--data-dir',str(profile),'--pdf-request',str(request),'--report',str(report)],env=env,capture_output=True,timeout=180)
    value=json.loads(report.read_text(encoding='utf-8'));assert result.returncode==0 and value['ok'],(name,result.returncode,value);return value

imported=run('import','import',{'paths':[str(pdf),str(scan),str(word)]});first=next(r for r in imported['documents'] if r['name']==safe_name(pdf.name))
rotated=run('rotate','transform',{'documents':[first['id']],'warningsAccepted':True,'options':{'action':'rotate','angle':90}})
scanned=next(r for r in imported['documents'] if r['name']==scan.name)
located=run('locate','locate',{'document':rotated['outputs'][0]['id'],'openPdf':True});assert Path(located['viewerPath']).suffix=='.pdf' and Path(located['documentPath']).is_file()
operations=['import','rotate','locate']
for action in ('split','reorder','compress','watermark','annotate','redact'):
    value=run(action,'transform',{'documents':[first['id']],'warningsAccepted':True,'options':{'action':action,'pages':'1','text':'REVISAR PROCEDENCIA','rect':[.1,.3,.8,.1],'regions':[{'page':1,'rect':[0,.05,1,.25]}]}})
    result_path=profile/'pdf-store'/value['outputs'][0]['relative']
    from pypdf import PdfReader
    reader=PdfReader(result_path);assert len(reader.pages)==1
    if action in ('watermark','annotate','redact'):
        import pypdfium2
        rendered=pypdfium2.PdfDocument(result_path);page=rendered[0];bitmap=page.render(scale=1.5,draw_annots=True)
        try:
            image=bitmap.to_pil().convert('RGB');image.save(root/(action+'-result.png'));image.close()
        finally:bitmap.close();page.close();rendered.close()
    if action=='annotate':assert '/AP' in reader.pages[0]['/Annots'][0].get_object()
    if action=='redact':assert not reader.pages[0].extract_text()
    operations.append(action)
merged=run('merge','transform',{'documents':[first['id'],scanned['id']],'warningsAccepted':True,'options':{'action':'merge'}})
operations.append('merge')
ocr=run('ocr','transform',{'documents':[scanned['id']],'warningsAccepted':True,'options':{'action':'ocr','language':'spa+eng'}})
from pypdf import PdfReader
ocr_result=Path(profile/'pdf-store'/ocr['outputs'][0]['relative']);assert 'INVENTARIO' in PdfReader(ocr_result).pages[0].extract_text()
export=root/'Entrega';export.mkdir();exported=run('export','export',{'document':ocr['outputs'][0]['id'],'destination':str(export)});assert Path(exported['file']).is_file()
request={'schemaVersion':1,'paths':[str(p) for p in paths],'reading':{'ocrMode':'auto','ocrLanguage':'spa+eng'}}
reply=subprocess.run([str(worker)],input=json.dumps(request).encode(),env=env,capture_output=True,timeout=180);reading=json.loads(reply.stdout);assert reply.returncode==0 and reading['ok'],reading
assert any(d['ocrPages'] for d in reading['documents']);assert any('Word' in d['name'] for d in reading['documents'])
(root/'reading.json').write_text(json.dumps(reading,ensure_ascii=False,indent=2),encoding='utf-8')
ui={}
for name,theme,width,height in [('pdf-dark','dark',1400,940),('pdf-light','light',1400,940),('pdf-compact','dark',1040,760)]:
    report=root/(name+'.json');result=subprocess.run([str(exe),'--data-dir',str(profile),'--smoke-test','--route','tool/workbench.document-summary','--pdf-tab','yes','--pdf-preview-id',first['id'],'--theme',theme,'--width',str(width),'--height',str(height),'--report',str(report),'--screenshot',str(root/(name+'.png'))],env=env,capture_output=True,timeout=60)
    value=json.loads(report.read_text(encoding='utf-8'));assert result.returncode==0 and value['ok'] and not value['qmlWarnings'] and value['pdfPreviewReady'],(name,result.returncode,value)
    for control in ('pdfOpenDocument','pdfShowFolder','pdfOpenExport'):
        assert value['pdfAccess'][control]['enabled'],(control,value['pdfAccess'])
    assert value['pdfAccess']['pdfDocumentPath']['text'].endswith('.pdf')
    assert value['pdfAccess']['pdfExportPath']['text']==exported['file']
    ui[name]=value
assert hashes=={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
validation={'ok':True,'syntheticOnly':True,'originalsUnchanged':True,'frozenReadingFormats':[p.suffix for p in paths],'pdfOperations':operations+['ocr','export'],'ui':ui,'hostSha256':hashlib.sha256(exe.read_bytes()).hexdigest(),'workerSha256':hashlib.sha256(worker.read_bytes()).hexdigest()}
(root/'pdf-validation.json').write_text(json.dumps(validation,indent=2,ensure_ascii=False),encoding='utf-8');print(json.dumps({'ok':True,'uiScenarios':len(ui),'formats':validation['frozenReadingFormats']}))
