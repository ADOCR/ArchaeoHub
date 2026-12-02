"""Aceptación local de formularios y QR con motor congelado y datos exclusivamente sintéticos."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import subprocess
import shutil
from PIL import Image
import zxingcpp


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--payload',type=Path,required=True)
    parser.add_argument('--workdir',type=Path,required=True)
    args=parser.parse_args();root=args.workdir.resolve();payload=args.payload.resolve()
    if root.exists() and any(root.iterdir()):raise ValueError('Usa una carpeta de prueba nueva.')
    root.mkdir(parents=True,exist_ok=True)
    names=('SystemRoot','WINDIR','TEMP','TMP','USERPROFILE','LOCALAPPDATA','APPDATA','COMSPEC','PROGRAMFILES','PROGRAMFILES(X86)')
    env={name:os.environ[name] for name in names if name in os.environ};env['PATH']=env['SystemRoot']+';'+env['SystemRoot']+'/System32'
    exe=payload/'ArchaeoHub.exe';database=root/'Materiales sintéticos.ahinv';profile=root/'Perfil QA'
    calls=[]

    def call(name,op,values=None,ok=True,**extra):
        request=root/(name+'-request.json');report=root/(name+'-result.json')
        request.write_text(json.dumps({'database':str(database),'op':op,'values':values or {},**extra},ensure_ascii=False),encoding='utf-8')
        process=subprocess.run([str(exe),'--data-dir',str(profile),'--inventory-request',str(request),'--report',str(report)],env=env,capture_output=True,timeout=100)
        result=json.loads(report.read_text(encoding='utf-8'))
        assert result['ok']==ok and process.returncode==(0 if ok else 14),(name,process.returncode,result)
        calls.append(name);return result

    call('create','create',metadata={'site':'QA-SYNTHETIC','project':'Prueba de formularios'})
    schema={'title':'Ingreso de campo','slug':'ingreso-campo','createMaterial':True,'fields':[
        {'id':'operation','label':'Operación','type':'text','required':True,'mapping':'operacion'},
        {'id':'box','label':'Caja','type':'text','mapping':'caja'},
        {'id':'bag','label':'Bolsa grande','type':'text','mapping':'bolsa_grande'},
        {'id':'small','label':'Bolsita','type':'text','mapping':'bolsita'},
        {'id':'quantity','label':'Cerámica','type':'number','mapping':'q_cer'},
        {'id':'collection','label':'Estado','type':'select','options':['Lavado','Pendiente']},
        {'id':'method','label':'Procedencia','type':'radio','options':['Campo','Laboratorio']},
        {'id':'review','label':'Necesita revisión','type':'checkbox'},
        {'id':'notes','label':'Descripción de revisión','type':'textarea','required':True,'visibleWhen':{'field':'review','equals':True}},
        {'id':'email','label':'Correo de contacto','type':'email'},
        {'id':'attachment','label':'Documento adjunto','type':'file'}]}
    form=call('save-template','forms.save',{'schema':schema})['savedForm']
    source=root/'Adjunto original á.txt';source.write_text('DATOS SINTÉTICOS',encoding='utf-8');original=source.read_bytes()
    values={'operation':'2','box':'01','bag':'A','small':'03','quantity':14,'collection':'Lavado','method':'Campo','review':True,'notes':'Revisar borde de fragmento','email':'qa@example.invalid','attachment':str(source)}
    submitted=call('submit','forms.submit',{'form':form['id'],'revision':1,'values':values})
    assert submitted['stats']['records']==1 and submitted['stats']['quantity']==14
    call('reject-required','forms.submit',{'form':form['id'],'revision':1,'values':{**values,'operation':'  '}},ok=False)
    call('reject-branch','forms.submit',{'form':form['id'],'revision':1,'values':{**values,'notes':''}},ok=False)
    responses=call('responses','forms.responses',{'form':form['id']})['responses'];assert responses['total']==1
    attachment=responses['rows'][0]['attachments'][0]
    call('attachment','forms.exportAttachment',{'attachment':attachment['id'],'output':str(root/'Adjunto exportado.txt')})
    assert (root/'Adjunto exportado.txt').read_bytes()==original==source.read_bytes()
    for suffix in ('csv','xlsx'):
        call('responses-'+suffix,'forms.exportResponses',{'form':form['id'],'output':str(root/('Respuestas.'+suffix))})
    call('template-json','forms.exportTemplate',{'form':form['id'],'output':str(root/'Plantilla.json')})
    labels=submitted['workspace']['labels'];box=next(r for r in labels if r['title']=='01')
    call('location','labels.location',{'label':box['id'],'location':'Depósito A / Estante 2'})
    decoded=[]
    for rounded in (False,True):
        output=root/('QR-redondeado.png' if rounded else 'QR-cuadrado.png')
        call('qr-'+str(rounded),'labels.export',{'label':box['id'],'output':str(output),'rounded':rounded})
        with Image.open(output) as image:
            result=zxingcpp.read_barcode(image)
            assert result and result.text==box['payload']
            decoded.append(result.text)
    call('reject-low-contrast','labels.export',{'label':box['id'],'output':str(root/'Contraste.png'),'foreground':'#ffffff','background':'#000000'},ok=False)
    assert call('selection-after-color-error','labels.resolve',{'payload':box['payload']})['selection']['id']==box['id']
    call('palette-color','labels.export',{'label':box['id'],'output':str(root/'Paleta.png'),'foreground':'#183f7a','background':'#fff8e7'})
    with Image.open(root/'Paleta.png') as image:
        decoded_color=zxingcpp.read_barcode(image);assert decoded_color and decoded_color.text==box['payload']
    call('qr-svg','labels.export',{'label':box['id'],'output':str(root/'Etiqueta.svg')})
    call('labels-sheet','labels.print',{'labels':[r['id'] for r in labels],'output':str(root/'Etiquetas.html')})
    call('preview','labels.preview',{'label':box['id']})
    resolved=call('resolve','labels.resolve',{'payload':box['payload']})['selection']
    assert resolved['location']=='Depósito A / Estante 2' and len(resolved['records'])==1
    call('no-overwrite','labels.export',{'label':box['id'],'output':str(root/'Etiqueta.svg')},ok=False)
    call('reject-external','labels.resolve',{'payload':'https://example.invalid'},ok=False)
    import pillow_heif
    pillow_heif.register_heif_opener()
    heic=root/'Foto sintética.HEIC';Image.new('RGB',(800,600),'#a4563a').save(heic,format='HEIF')
    call('submit-heic','forms.submit',{'form':form['id'],'revision':1,'values':{**values,'attachment':str(heic)}})
    media=root/'Miniaturas';media.mkdir()
    located=call('explore-locate','explore.locate',{'text':box['payload']})['explorer']
    assert located['title']=='Caja 01' and located['photoCount']==1
    photo=next(r['photo'] for r in located['records']['rows'] if r['photo'])
    shown=call('explore-heic','explore.photo',{'attachment':photo},mediaDir=str(media))['photo']
    with Image.open(media/shown['file']) as image:assert image.size==(800,600)
    call('explore-foreign','explore.locate',{'text':'archaeohub:inventory:incompleto'},ok=False)
    backup=root/'Respaldo.ahinv';call('backup','forms.backup',{'output':str(backup)})
    moved=root/'Otra unidad';moved.mkdir();database=moved/'Inventario trasladado.ahinv';shutil.copy2(backup,database)
    assert call('resolve-moved','labels.resolve',{'payload':box['payload']})['selection']['location']==resolved['location']
    ui={}
    for name,theme,width,height,extra in [('form-dark','dark',1440,1000,['--inventory-forms']),('labels-light','light',1440,1000,['--inventory-labels']),('form-compact','dark',1040,760,['--inventory-forms']),('editor-dark','dark',1440,1000,['--inventory-form-editor']),*[('palette-'+mode,'light',1440,1000,['--inventory-labels','--inventory-appearance',mode]) for mode in ('preset','palette','custom','custom-apply','contrast')]]:
        report=root/(name+'.json')
        process=subprocess.run([str(exe),'--data-dir',str(root/(name+'-profile')),'--smoke-test','--route','tool/workbench.inventory','--inventory-open',str(database),*extra,'--theme',theme,'--width',str(width),'--height',str(height),'--report',str(report),'--screenshot',str(root/(name+'.png'))],env=env,capture_output=True,timeout=90)
        result=json.loads(report.read_text(encoding='utf-8'))
        assert process.returncode==0 and result['ok'] and not result['qmlWarnings'],(name,process.returncode,result,process.stderr.decode(errors='replace'))
        if name in ('palette-preset','palette-custom-apply','palette-contrast'):
            with Image.open(root/(name+'.png')) as screenshot:
                decoded_screen=zxingcpp.read_barcode(screenshot)
                assert decoded_screen,(name,'El QR visible no se pudo leer')
                position=decoded_screen.position
                bounds=(position.top_left.x,position.top_left.y,position.bottom_right.x,position.bottom_right.y)
                colors=screenshot.convert('RGB').crop(bounds).getcolors(100000)
                expected={'palette-preset':(24,63,122),'palette-custom-apply':(73,48,95),'palette-contrast':(23,54,93)}[name]
                assert colors and any(count>20 and color==expected for count,color in colors),(name,'El QR no muestra el color elegido')
        ui[name]=result
    result={'ok':True,'syntheticOnly':True,'originalUnchanged':source.read_bytes()==original,'calls':calls,'decodedQr':decoded,'ui':ui,'hostSha256':hashlib.sha256(exe.read_bytes()).hexdigest(),'workerSha256':hashlib.sha256((payload/'modules/inventory/engine/InventoryWorker.exe').read_bytes()).hexdigest()}
    (root/'forms-validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'ok':True,'operations':len(calls),'decodedQr':len(decoded),'ui':len(ui)}))


if __name__=='__main__':main()
