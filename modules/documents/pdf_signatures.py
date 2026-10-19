"""Consentimiento local y marcas de firma de bajo riesgo, sin identificación ni firma regulada."""
from datetime import datetime, timezone, timedelta
from io import BytesIO
from pathlib import Path
import base64
import hashlib
import html
import json
import secrets
import zipfile
from pypdf import PdfWriter
from pdf_store import WARNING, canonical, sha, utc
from pdf_transform import checked_reader, rectangle, rendered_page, overlay

CONSENT_TEXT="He revisado el PDF cuyo hash se indica, acepto colocar mi nombre en los campos señalados y entiendo que este flujo no verifica mi identidad ni genera una firma regulada."


def invitation(store, document, options):
    if options.get('acknowledged') is not True:
        raise ValueError('Lee y acepta el aviso de uso personal y de bajo riesgo antes de preparar invitaciones.')
    path=store.path(document);reader=checked_reader(path)
    if len(reader.pages)>20:raise ValueError('Este flujo de firmas básicas admite hasta 20 páginas.')
    fields=options.get('fields',[])
    if not isinstance(fields,list) or not 1<=len(fields)<=50:raise ValueError('Coloca entre 1 y 50 campos de firma.')
    signers={}
    for index,field in enumerate(fields):
        if not isinstance(field,dict) or type(field.get('page')) is not int or not 1<=field['page']<=len(reader.pages):raise ValueError('Campo en una página inexistente.')
        rectangle(field.get('rect'))
        signer=field.get('signer','').strip()
        if not signer or len(signer)>100:raise ValueError('Asigna un nombre de firmante a cada campo.')
        field['id']=str(index+1)
        signers[signer]={'token':secrets.token_urlsafe(32)}
    if len(signers)>8:raise ValueError('Máximo ocho firmantes por solicitud local.')
    expires=(datetime.now(timezone.utc)+timedelta(days=7)).isoformat(timespec='microseconds')
    if document['expires'] and document['expires']<expires:expires=document['expires']
    session=secrets.token_hex(16)
    import pypdfium2
    pdf=pypdfium2.PdfDocument(path);images=[]
    try:
        for i in range(len(pdf)):
            image,_,_=rendered_page(pdf,i,85)
            try:
                stream=BytesIO();image.save(stream,format='JPEG',quality=75)
                images.append('data:image/jpeg;base64,'+base64.b64encode(stream.getvalue()).decode('ascii'))
            finally:image.close()
    finally:pdf.close()
    reserved=store.reserve('invitaciones-locales.zip','invitation')
    with zipfile.ZipFile(reserved[1],'x',zipfile.ZIP_DEFLATED) as packet:
        packet.write(path,'documento.pdf')
        packet.writestr('LEEME.txt',WARNING+'\n\nEnvía manualmente el HTML correspondiente y documento.pdf. No hay envío automático. Cada enlace/token equivale a autorización de acceso: compártelo sólo con su destinatario. El destinatario devuelve un archivo JSON de consentimiento. La identidad declarada no se verifica. Caduca: '+expires+'\nSHA-256 PDF: '+document['sha256'])
        for index,(signer,info) in enumerate(signers.items(),1):
            payload={'schemaVersion':1,'session':session,'documentSha256':document['sha256'],'signer':signer,'token':info['token'],'fields':[f['id'] for f in fields if f['signer']==signer],'expires':expires,'consentVersion':1}
            data=canonical(payload).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
            nonce=secrets.token_urlsafe(20)
            pages=''
            for number,image in enumerate(images,1):
                boxes=''.join(f'<span class="field" style="left:{f["rect"][0]*100}%;top:{f["rect"][1]*100}%;width:{f["rect"][2]*100}%;height:{f["rect"][3]*100}%">{html.escape(signer)}</span>' for f in fields if f['page']==number and f['signer']==signer)
                pages+=f'<figure><div class="page"><img alt="Página {number}" src="{image}">{boxes}</div><figcaption>Página {number}</figcaption></figure>'
            content='''<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'nonce-NONCE'; connect-src 'none'; form-action 'none'; base-uri 'none'"><title>Consentimiento local ArchaeoHub</title><style>body{font:16px system-ui;background:#f4f7f8;color:#152b35;max-width:900px;margin:24px auto;padding:20px}aside{background:#fff0c7;padding:18px;border-radius:12px}.page{position:relative}img{width:100%;display:block}.field{position:absolute;box-sizing:border-box;border:2px solid #087f80;background:#9eeadd99;overflow:hidden}input{padding:12px;font:inherit}button{padding:12px;margin:16px}label{display:block;margin:16px 0}code{overflow-wrap:anywhere}figure{margin:18px 0}</style><h1>Revisión y consentimiento</h1><aside>WARNING</aside><p>Destinatario: <strong>SIGNER</strong>. Esta es una invitación exportada, sin servidor ni envío de datos.</p><p>Abre también documento.pdf y comprueba el SHA-256: <code>HASH</code>.</p><p>Caduca: EXPIRY. Las vistas previas sirven de guía; revisa el PDF completo.</p>PAGES<label>Nombre que declaras: <input id="name" maxlength="100" autocomplete="off"></label><label><input type="checkbox" id="consent"> He revisado el PDF cuyo hash se indica, acepto colocar mi nombre en los campos señalados y entiendo que este flujo no verifica mi identidad ni genera una firma regulada.</label><button id="save" disabled>Guardar respuesta de consentimiento</button><p id="status" role="status"></p><script nonce="NONCE">const request=PAYLOAD;const name=document.getElementById('name'),consent=document.getElementById('consent'),save=document.getElementById('save'),status=document.getElementById('status');function update(){save.disabled=!consent.checked||!name.value.trim()||Date.now()>=Date.parse(request.expires)}name.addEventListener('input',update);consent.addEventListener('change',update);save.addEventListener('click',()=>{update();if(save.disabled)return;const response={...request,name:name.value.trim(),consent:true,consentText:document.querySelector('label:has(#consent)').textContent.trim(),clientAt:new Date().toISOString()};const url=URL.createObjectURL(new Blob([JSON.stringify(response,null,2)],{type:'application/json'}));const link=document.createElement('a');link.href=url;link.download='consentimiento-'+request.session+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);status.textContent='Respuesta guardada. Devuélvela manualmente a quien preparó el documento.';});</script></html>'''
            for key,value in {'NONCE':nonce,'WARNING':html.escape(WARNING),'SIGNER':html.escape(signer),'HASH':document['sha256'],'EXPIRY':html.escape(expires),'PAGES':pages,'PAYLOAD':data}.items():content=content.replace(key,value)
            packet.writestr(f'firmante-{index}.html',content)
    body={'documentSha256':document['sha256'],'fields':fields,'signers':{name:hashlib.sha256(info['token'].encode()).hexdigest() for name,info in signers.items()},'expires':expires,'warning':WARNING,'consentText':CONSENT_TEXT,'consentVersion':1}
    store.db.execute('INSERT INTO sessions VALUES(?,?,?,NULL)',(session,document['id'],canonical(body)))
    row=store.register(reserved,'invitaciones-locales.zip','invitation',[document['id']],{'session':session,'warning':WARNING},expires)
    store.event('invitation.prepared',{'session':session,'documentSha256':document['sha256'],'signers':list(signers),'outcome':'prepared-not-sent','packetSha256':row['sha256']})
    return {'session':session,'output':row,'message':'Invitaciones preparadas. Expórtalas y compártelas manualmente; no se envió ningún mensaje.'}


def session_body(store, ident):
    session=store.db.execute('SELECT * FROM sessions WHERE id=?',(ident,)).fetchone()
    if session is None:raise ValueError('Solicitud de firma no encontrada.')
    if session['sealed']:raise ValueError('La solicitud ya está cerrada. El documento sellado es inmutable.')
    body=json.loads(session['body'])
    if body['expires']<=utc():raise ValueError('La invitación caducó. Prepara otra solicitud y vuelve a pedir consentimiento.')
    return session,body


def receive(store, response_path):
    path=Path(response_path)
    if not path.is_file() or path.is_symlink() or path.stat().st_size>128*1024:raise ValueError('Selecciona una respuesta JSON local de hasta 128 KB.')
    response=json.loads(path.read_text(encoding='utf-8-sig'))
    session,body=session_body(store,response.get('session'))
    signer=response.get('signer')
    token=response.get('token','')
    if not isinstance(token,str) or not isinstance(signer,str) or not secrets.compare_digest(body['signers'].get(signer,''),hashlib.sha256(token.encode()).hexdigest()):raise ValueError('La respuesta no corresponde a una invitación autorizada.')
    expected=[f['id'] for f in body['fields'] if f['signer']==signer]
    if response.get('consent') is not True or response.get('documentSha256')!=body['documentSha256'] or response.get('fields')!=expected:
        raise ValueError('Falta consentimiento explícito o no coincide el documento y sus campos.')
    name=response.get('name','')
    if not isinstance(name,str) or not 1<=len(name.strip())<=100 or any(ord(c)<32 for c in name):raise ValueError('El nombre declarado no es válido.')
    text=response.get('consentText','')
    if text!=body.get('consentText') or response.get('consentVersion')!=body.get('consentVersion'):raise ValueError('La respuesta no conserva el texto y la versión del consentimiento solicitado.')
    record={'name':name.strip(),'consent':True,'consentText':text,'clientAt':str(response.get('clientAt',''))[:100],'receivedAt':utc(),'documentSha256':body['documentSha256'],'responseSha256':sha(path),'fields':expected,'identityVerified':False}
    try:store.db.execute('INSERT INTO consents VALUES(?,?,?)',(session['id'],signer,canonical(record)))
    except Exception as exc:raise ValueError('Ya existe una respuesta de ese firmante. No se reemplazó su consentimiento.') from exc
    store.event('consent.received',{'session':session['id'],'signer':signer,**record,'outcome':'imported-local-response'})
    return {'session':session['id'],'message':'Consentimiento registrado. La identidad declarada no fue verificada.'}


def seal(store, ident):
    session,body=session_body(store,ident)
    responses={r['signer']:json.loads(r['body']) for r in store.db.execute('SELECT * FROM consents WHERE session=?',(ident,))}
    if set(responses)!=set(body['signers']):raise ValueError('Faltan consentimientos de uno o más firmantes.')
    document=store.get(session['document']);path=store.path(document)
    if document['sha256']!=body['documentSha256']:raise ValueError('El documento de la solicitud cambió.')
    writer=PdfWriter();writer.clone_document_from_reader(checked_reader(path))
    for field in body['fields']:
        record=responses[field['signer']]
        overlay(writer.pages[field['page']-1],record['name']+' · '+record['receivedAt'][:10],field['rect'])
    writer.add_metadata({'/Producer':'ArchaeoHub - consentimiento local no regulado','/Subject':WARNING})
    reserved=store.reserve('documento-con-consentimiento.pdf')
    with reserved[1].open('xb') as output:writer.write(output)
    row=store.register(reserved,'documento-con-consentimiento.pdf',parents=[document['id']],details={'session':ident,'signatureType':'typed-visual-consent','identityVerified':False,'warning':WARNING})
    receipt={'schemaVersion':1,'session':ident,'sealedAt':utc(),'originalSha256':document['sha256'],'finalSha256':row['sha256'],'consents':responses,'warning':WARNING,'identityVerified':False,'qualifiedSignature':False}
    proof=store.reserve('constancia-consentimiento.json');proof[1].write_text(canonical(receipt),encoding='utf-8')
    receipt_row=store.register(proof,'constancia-consentimiento.json',parents=[row['id']],details={'session':ident})
    store.db.execute('UPDATE sessions SET sealed=? WHERE id=?',(row['id'],ident))
    store.event('signature.sealed',{'session':ident,'document':row['id'],'finalSha256':row['sha256'],'receiptSha256':receipt_row['sha256'],'outcome':'sealed-locally-no-identity-verification'})
    return {'outputs':[row,receipt_row],'message':'PDF y constancia sellados con SHA-256. Es una marca visual con consentimiento, sin certificación de identidad.'}
