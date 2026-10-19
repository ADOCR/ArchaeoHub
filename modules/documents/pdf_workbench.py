"""Protocolo local del espacio PDF; no abre conexiones ni modifica originales externos."""
from pathlib import Path
from io import BytesIO
import json
import shutil
from pdf_store import Store, WARNING, canonical, restore
from pdf_transform import preflight, checked_reader, transform, rendered_page, office_pdf


def dispatch(request, progress=lambda **_:None):
    if request.get('schemaVersion')!=1:raise ValueError('Protocolo PDF no compatible.')
    action=request.get('op','').removeprefix('pdf.')
    if action=='restore':
        folder=restore(request['archive'],request['destination'])
        with Store(folder) as store:
            return {'restored':True,'folder':folder,'documents':store.listing(),'sessions':[],'warning':WARNING,'message':'Respaldo restaurado en una carpeta nueva; el almacén anterior se conservó.'}
    root=request.get('store')
    if not isinstance(root,str) or not root.strip():raise ValueError('Elige una carpeta para tu almacén PDF local.')
    flag=Path(request['cancelFile']) if request.get('cancelFile') else None
    cancelled=lambda:bool(flag and flag.exists())
    with Store(root) as store:
        store.operation=action
        options=request.get('options',{})
        if not isinstance(options,dict):raise ValueError('Opciones PDF inválidas.')
        result={}
        if action=='status':result={'history':store.verify_log(),'message':'Almacén local listo. Selecciona o importa un documento.'}
        elif action=='import':
            paths=request.get('paths',[])
            if not isinstance(paths,list) or not 1<=len(paths)<=32:raise ValueError('Selecciona entre 1 y 32 archivos.')
            rows=[]
            for index,path in enumerate(paths):
                if cancelled():raise InterruptedError('Importación cancelada.')
                progress(progress=index/len(paths),message='Conservando copia del original…')
                row=store.import_file(path)
                if Path(path).suffix.lower()=='.pdf':row['preflight']=preflight(store.path(row))
                rows.append(row)
            result={'outputs':rows,'message':f'{len(rows)} originales conservados en tu almacén.'}
        elif action=='locate':
            row=store.get(request.get('document'));path=store.path(row)
            result={'document':row,'documentPath':str(path),'message':'Archivo verificado y disponible en el almacén local.'}
            if request.get('openPdf') is True:
                if not row['isPdf']:raise ValueError('Selecciona un PDF para abrirlo en el visor.')
                if path.suffix.lower()!='.pdf':
                    checked_reader(path)
                    reserved=store.reserve('vista-pdf.pdf','preview')
                    with path.open('rb') as src,reserved[1].open('xb') as dst:shutil.copyfileobj(src,dst)
                    cached=store.register(reserved,'vista-pdf.pdf','preview',[row['id']])
                    if cached['sha256']!=row['sha256']:raise ValueError('La copia para el visor no coincide con el documento.')
                    result['viewerPath']=str(store.path(cached))
                else:result['viewerPath']=str(path)
        elif action in ('inspect','preview'):
            row=store.get(request.get('document'));path=store.path(row)
            info=preflight(path)
            if action=='inspect':result={'inspection':info,'document':row,'message':'Revisión terminada. Comprueba las advertencias antes de transformar.'}
            else:
                import pypdfium2
                page=request.get('page',1)
                if type(page) is not int or not 1<=page<=info['pageCount']:raise ValueError('Página de vista previa inexistente.')
                document=pypdfium2.PdfDocument(path)
                try:image,width,height=rendered_page(document,page-1,100)
                finally:document.close()
                try:
                    reserved=store.reserve('vista-previa.png','preview');image.save(reserved[1],format='PNG')
                finally:image.close()
                preview=store.register(reserved,'vista-previa.png','preview',[row['id']],{'page':page})
                result={'preview':str(store.path(preview)),'inspection':info,'document':row,'documentPath':str(path),'message':f'Página {page}. Las zonas se indican desde la esquina superior izquierda.'}
        elif action=='transform':
            ids=request.get('documents',[])
            if not isinstance(ids,list) or not 1<=len(ids)<=32 or len(set(ids))!=len(ids):raise ValueError('Selecciona documentos distintos para la operación.')
            rows=[store.get(ident) for ident in ids];paths=[store.path(row) for row in rows]
            warnings=[]
            for path in paths:warnings+=preflight(path)['warnings']
            if request.get('warningsAccepted') is not True:raise ValueError('Revisa y acepta las advertencias de fuentes, formularios y firmas antes de continuar.')
            outputs=[]
            for index,(writer,details,resources) in enumerate(transform(paths,options,cancelled,progress),1):
                if cancelled():raise InterruptedError('Operación cancelada antes de publicar.')
                name=f'{Path(rows[0]["name"]).stem}-{options["action"]}-{index}.pdf'
                reserved=store.reserve(name)
                try:
                    with reserved[1].open('xb') as stream:writer.write(stream)
                    checked_reader(reserved[1])
                    details['warnings']=list(dict.fromkeys(warnings+details.get('warnings',[])))
                    outputs.append(store.register(reserved,name,parents=ids,details=details,expires=options.get('expires')))
                finally:
                    writer.close()
                    for stream in resources:stream.close()
            store.event('transform.completed',{'operation':options['action'],'inputs':[{'id':r['id'],'sha256':r['sha256']} for r in rows],'outputs':[{'id':r['id'],'sha256':r['sha256']} for r in outputs]})
            result={'outputs':outputs,'warnings':list(dict.fromkeys(warnings)),'message':f'Operación terminada: {len(outputs)} resultados versionados. Los originales se conservaron.'}
        elif action=='office':
            row=store.get(request.get('document'));path=store.path(row)
            if path.suffix.lower() not in ('.doc','.docx','.odt','.xlsx','.xls','.ods','.pptx','.ppt','.odp'):raise ValueError('Selecciona un documento Office.')
            if request.get('warningsAccepted') is not True:raise ValueError('Acepta la advertencia de cambios de fuentes y diseño.')
            reserved=store.reserve(Path(row['name']).stem+'-office.pdf')
            details=office_pdf(path,reserved[1],options.get('executable'),cancelled)
            output=store.register(reserved,Path(row['name']).stem+'-office.pdf',parents=[row['id']],details=details)
            result={'outputs':[output],'message':'Office convertido a PDF local. Revisa el diseño antes de exportar.'}
        elif action=='export':result={'file':store.export(request.get('document'),request['destination']),'message':'Copia verificada guardada en la carpeta elegida.'}
        elif action=='delete':
            store.delete(request.get('document'),request.get('confirmation'));result={'message':'Copia administrada eliminada. Se conservan el hash y el historial; el original externo no se modificó.'}
        elif action=='expire':
            from datetime import datetime,timezone
            row=store.get(request.get('document'));store.path(row)
            value=request.get('expires')
            if value:
                value=datetime.fromisoformat(value)
                if value.tzinfo is None or value<=datetime.now(timezone.utc):raise ValueError('Indica una fecha futura con zona horaria.')
                value=value.astimezone(timezone.utc).isoformat(timespec='microseconds')
            store.db.execute('UPDATE documents SET expires=? WHERE id=?',(value or None,row['id']))
            store.event('document.expiry',{'document':row['id'],'sha256':row['sha256'],'expires':value or None})
            result={'message':'Caducidad actualizada. Las copias ya exportadas no se pueden revocar.'}
        elif action=='backup':result={'file':store.backup(request['destination'],progress,cancelled),'message':'Respaldo local creado con base de datos, archivos e historial.'}
        elif action=='history':result={'history':store.verify_log(),'events':[dict(r) for r in store.db.execute('SELECT * FROM events ORDER BY seq DESC LIMIT 200')],'message':'Historial verificado. El propietario del disco puede modificar sus archivos; esto no es un sello de tiempo certificado.'}
        elif action=='invite':
            from pdf_signatures import invitation
            result=invitation(store,store.get(request.get('document')),options)
        elif action=='consent':
            from pdf_signatures import receive
            result=receive(store,request['response'])
        elif action=='seal':
            from pdf_signatures import seal
            result=seal(store,request['session'])
        else:raise ValueError('Acción PDF no compatible.')
        sessions=[]
        for row in store.db.execute('SELECT * FROM sessions ORDER BY rowid DESC LIMIT 100'):
            body=json.loads(row['body'])
            received=store.db.execute('SELECT count(*) FROM consents WHERE session=?',(row['id'],)).fetchone()[0]
            sessions.append({'id':row['id'],'document':row['document'],'signers':list(body['signers']),'received':received,'required':len(body['signers']),'sealed':row['sealed'],'expires':body['expires']})
        return {**result,'documents':store.listing(),'sessions':sessions,'store':str(store.root),'warning':WARNING}
