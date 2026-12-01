"""Transformaciones PDF aisladas, con límites y resultados que nunca reemplazan originales."""
from pathlib import Path
from io import BytesIO
from html.parser import HTMLParser
import base64
import html
import json
import math
import os
import re
import textwrap
import shutil
import subprocess
import tempfile
import time
import signal
import zipfile
from xml.etree import ElementTree as ET
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject, DictionaryObject, DecodedStreamObject, NumberObject, ArrayObject, FloatObject, TextStringObject
from pdf_store import MAX_FILE, safe_name

MAX_PAGES = 400
MAX_RASTER_PAGES = 50


def checked_reader(path):
    from pypdf.errors import PdfReadError
    try:reader=PdfReader(path,strict=False)
    except PdfReadError as exc:raise ValueError('No se pudo leer el PDF: está dañado o no es compatible. Conserva el original y prueba una copia reparada.') from exc
    if reader.is_encrypted:
        raise ValueError('PDF cifrado: desbloquea una copia autorizada antes de importarla. No se quitará su protección.')
    if not 1 <= len(reader.pages) <= MAX_PAGES:
        raise ValueError(f'Admite entre 1 y {MAX_PAGES} páginas por PDF.')
    for page in reader.pages:
        if not all(math.isfinite(float(v)) and 0 < float(v) <= 14400 for v in (page.mediabox.width,page.mediabox.height)):
            raise ValueError('El PDF contiene dimensiones de página no admitidas.')
    return reader


def preflight(path):
    reader = checked_reader(path)
    fields = reader.get_fields() or {}
    signatures = any(field.get('/FT') == '/Sig' for field in fields.values())
    pages = []
    fonts = set()
    for index,page in enumerate(reader.pages):
        resources = page.get('/Resources',{})
        resources = resources.get_object() if hasattr(resources,'get_object') else resources
        for font in resources.get('/Font',{}).get_object().values() if hasattr(resources.get('/Font',{}),'get_object') else resources.get('/Font',{}).values():
            fonts.add(str(font.get_object().get('/BaseFont','fuente desconocida')))
        pages.append({'page':index+1,'width':float(page.mediabox.width),'height':float(page.mediabox.height),'rotation':page.rotation})
    warnings = ['Revisa la vista previa: las fuentes, formularios, enlaces y anotaciones pueden variar según la operación.']
    if fonts:warnings.append('Fuentes detectadas: '+', '.join(sorted(fonts)[:20])+'. La sustitución de fuentes puede cambiar la apariencia.')
    if fields:warnings.append('Contiene formularios. Extraer, combinar o rasterizar puede alterar campos y sus valores.')
    if signatures:warnings.append('Contiene campos de firma. Cualquier cambio puede invalidar firmas previas; se conserva el original.')
    warnings.append('El resultado no conserva validez criptográfica de firmas previas. No se elimina cifrado de documentos protegidos.')
    return {'pages':pages,'pageCount':len(pages),'fields':len(fields),'signatures':signatures,'fonts':sorted(fonts),'warnings':warnings}


def page_selection(value, count, allow_duplicates=False):
    if value in (None,''):
        return list(range(count))
    if isinstance(value,list):
        numbers = value
    elif isinstance(value,str) and len(value)<4000:
        numbers = []
        for token in value.split(','):
            token = token.strip()
            if re.fullmatch(r'\d+',token):numbers.append(int(token))
            elif re.fullmatch(r'\d+-\d+',token):
                first,last = map(int,token.split('-'))
                if last<first or last-first>MAX_PAGES:raise ValueError('Rango de páginas inválido.')
                numbers.extend(range(first,last+1))
            else:raise ValueError('Indica páginas como 1,3,5-8; se numeran desde 1.')
    else:raise ValueError('Selección de páginas inválida.')
    if not numbers or len(numbers)>MAX_PAGES or any(type(n) is not int or n<1 or n>count for n in numbers):
        raise ValueError('La selección contiene páginas inexistentes o demasiadas páginas.')
    if not allow_duplicates and len(numbers)!=len(set(numbers)):
        raise ValueError('No repitas páginas en esta operación.')
    return [n-1 for n in numbers]


def rectangle(value):
    if not isinstance(value,list) or len(value)!=4 or any(type(n) not in (int,float) or not math.isfinite(n) for n in value):
        raise ValueError('El rectángulo debe contener [x,y,ancho,alto] entre 0 y 1.')
    x,y,w,h = value
    if min(x,y)<0 or min(w,h)<=0 or x+w>1.000001 or y+h>1.000001:
        raise ValueError('El rectángulo debe quedar dentro de la página.')
    return value


def overlay(page, text, rect, annotation=False):
    from pypdf.annotations import FreeText
    page.transfer_rotation_to_content()
    x,y,w,h = rectangle(rect)
    width,height = float(page.cropbox.width),float(page.cropbox.height)
    left,bottom = float(page.cropbox.left)+x*width,float(page.cropbox.top)-(y+h)*height
    if annotation:
        try:text.encode('cp1252')
        except UnicodeEncodeError as exc:raise ValueError('La anotación visual admite letras latinas y tildes; no se sustituyeron caracteres.') from exc
        box_width,box_height=w*width,h*height
        for size in range(12,5,-1):
            lines=[]
            for paragraph in text.splitlines() or [text]:lines+=textwrap.wrap(paragraph,width=max(1,int((box_width-8)/(size*.6)))) or ['']
            if box_width>=16 and len(lines)*size*1.25<=box_height-8:break
        else:raise ValueError('La zona de anotación es demasiado pequeña para su texto. Amplíala o escribe una nota más corta.')
        note=FreeText(text=text,rect=(left,bottom,left+box_width,bottom+box_height),font='Helvetica',font_size=f'{size}pt',font_color='000000',background_color='FFF2A8')
        font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica'),NameObject('/Encoding'):NameObject('/WinAnsiEncoding')})
        appearance=DecodedStreamObject();appearance.update({NameObject('/Type'):NameObject('/XObject'),NameObject('/Subtype'):NameObject('/Form'),NameObject('/BBox'):ArrayObject([FloatObject(0),FloatObject(0),FloatObject(box_width),FloatObject(box_height)]),NameObject('/Resources'):DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/AHNote'):font})})})
        commands=[f'q 1 .95 .66 rg 0 0 {box_width:.3f} {box_height:.3f} re f 0 G .6 w 0 0 {box_width:.3f} {box_height:.3f} re S BT /AHNote {size} Tf 0 g']
        for index,line in enumerate(lines):commands.append(f'1 0 0 1 4 {box_height-5-size-index*size*1.25:.3f} Tm <{line.encode("cp1252").hex()}> Tj')
        commands.append('ET Q');appearance.set_data('\n'.join(commands).encode('ascii'))
        # Los streams de apariencia deben ser indirectos para que distintos visores dibujen el mismo texto.
        writer=page.indirect_reference.pdf
        note[NameObject('/AP')]=DictionaryObject({NameObject('/N'):writer._add_object(appearance)})
        note[NameObject('/DA')]=TextStringObject(f'/AHNote {size} Tf 0 g')
        return note
    font = DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica'),NameObject('/Encoding'):NameObject('/WinAnsiEncoding')})
    resources = page.get('/Resources')
    if resources is None:resources=DictionaryObject();page[NameObject('/Resources')]=resources
    resources=resources.get_object()
    fonts=resources.get('/Font')
    if fonts is None:fonts=DictionaryObject();resources[NameObject('/Font')]=fonts
    fonts=fonts.get_object()
    # Nombre reservado único para no sustituir fuentes que ya utiliza el documento.
    key=NameObject('/AH'+str(len(fonts)))
    while key in fonts:key=NameObject(str(key)+'X')
    fonts[key]=font
    try:encoded=text.encode('cp1252').hex()
    except UnicodeEncodeError as exc:raise ValueError('La marca visual admite letras latinas y tildes. Elige texto compatible; no se sustituyeron caracteres del nombre.') from exc
    size=min(24,max(6,h*height*.7),max(6,w*width/max(1,len(text))/.6))
    stream=DecodedStreamObject()
    stream.set_data(f'q 0.3 0.3 0.3 rg BT {key} {size:.3f} Tf 1 0 0 1 {left:.3f} {bottom+2:.3f} Tm <{encoded}> Tj ET Q'.encode('ascii'))
    existing=page.get_contents()
    data=(existing.get_data()+b'\n') if existing is not None else b''
    stream.set_data(data+stream.get_data())
    page[NameObject('/Contents')]=stream


def rendered_page(document, index, dpi=144):
    from PIL import Image
    page=document[index]
    try:
        width,height=page.get_size()
        if not all(math.isfinite(v) and 0<v<=14400 for v in (width,height)):
            raise ValueError('Dimensiones PDF no admitidas.')
        scale=min(dpi/72,math.sqrt(12000000/(width*height)))
        bitmap=page.render(scale=scale,draw_annots=True,may_draw_forms=True)
        try:return bitmap.to_pil().convert('RGB'),width,height
        finally:bitmap.close()
    finally:page.close()


class Words(HTMLParser):
    def __init__(self):
        super().__init__();self.words=[];self.current=None;self.depth=0
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if self.current is not None:self.depth+=1
        elif 'ocrx_word' in attrs.get('class','').split():
            match=re.search(r'bbox (\d+) (\d+) (\d+) (\d+)',attrs.get('title',''))
            if match:self.current=[tuple(map(int,match.groups())),[]];self.depth=1
    def handle_data(self,data):
        if self.current is not None:self.current[1].append(data)
    def handle_endtag(self,tag):
        if self.current is not None:
            self.depth-=1
            if self.depth==0:self.words.append((self.current[0],''.join(self.current[1])));self.current=None


def add_search_text(page, hocr, pixels):
    words=Words();words.feed(hocr)
    width,height=float(page.mediabox.width),float(page.mediabox.height)
    sx,sy=width/pixels[0],height/pixels[1]
    font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica'),NameObject('/Encoding'):NameObject('/WinAnsiEncoding')})
    resources=page['/Resources'].get_object();fonts=resources.get('/Font',DictionaryObject()).get_object();resources[NameObject('/Font')]=fonts
    fonts[NameObject('/AHOcr')]=font
    commands=['q BT 3 Tr']
    for (x1,y1,x2,y2),text in words.words:
        if not text or x2<=x1 or y2<=y1:continue
        size=max(1,(y2-y1)*sy)
        spacing=max(1,min(300,100*(x2-x1)*sx/max(1,len(text)*size*.5)))
        commands.append(f'/AHOcr {size:.3f} Tf {spacing:.3f} Tz 1 0 0 1 {x1*sx:.3f} {height-y2*sy:.3f} Tm <{text.encode("cp1252",errors="replace").hex()}> Tj')
    commands.append('ET Q')
    stream=DecodedStreamObject();stream.set_data(page.get_contents().get_data()+b'\n'+'\n'.join(commands).encode('ascii'))
    page[NameObject('/Contents')]=stream


def rasterize(path, options, cancelled, progress, page_count):
    action=options['action']
    # Validaciones que no requieren el motor de rasterización, para que una entrada
    # inválida falle con su mensaje preciso aunque pypdfium2 no esté preparado.
    regions=options.get('regions',[])
    if action=='redact' and not regions:raise ValueError('Marca al menos una zona para eliminar su contenido.')
    for region in regions:
        rectangle(region.get('rect'))
        if type(region.get('page')) is not int or not 1<=region['page']<=page_count:raise ValueError('Página de zona inexistente.')
    if page_count>MAX_RASTER_PAGES:raise ValueError(f'La rasterización admite hasta {MAX_RASTER_PAGES} páginas por lote.')
    import pypdfium2
    from PIL import ImageDraw
    writer=PdfWriter();retained=[]
    document=pypdfium2.PdfDocument(path)
    engine=None
    confidence=[]
    try:
        if action=='ocr':
            try:import tesserocr
            except ImportError as exc:raise ValueError('Falta el motor OCR local. Usa la instalación completa del Hub o prepara requirements-reading.txt y sus idiomas.') from exc
            from document_process import runtime_directory
            language=options.get('language','spa+eng')
            if language not in ('spa','eng','spa+eng'):raise ValueError('Idioma OCR no admitido.')
            data=runtime_directory()/'tessdata'
            if not all((data/(name+'.traineddata')).is_file() for name in language.split('+')):raise ValueError('Faltan los idiomas OCR locales. Repara la instalación del Hub o prepara el runtime documental.')
            engine=tesserocr.PyTessBaseAPI(path=str(data),lang=language,oem=tesserocr.OEM.LSTM_ONLY)
        for index in range(len(document)):
            if cancelled():raise InterruptedError('Operación cancelada; no se publicó un resultado incompleto.')
            progress(progress=index/len(document),message=f'Procesando página {index+1} de {len(document)}…')
            image,width,height=rendered_page(document,index,300 if action=='ocr' else 144 if action=='redact' else 100)
            try:
                if action=='redact':
                    draw=ImageDraw.Draw(image)
                    for region in regions:
                        if region['page']==index+1:
                            x,y,w,h=rectangle(region['rect'])
                            draw.rectangle((math.floor(x*image.width),math.floor(y*image.height),math.ceil((x+w)*image.width),math.ceil((y+h)*image.height)),fill='black')
                hocr=''
                if engine:
                    engine.SetImage(image)
                    if not engine.Recognize(timeout=30000):raise ValueError('Una página superó el tiempo OCR. Divide el documento.')
                    hocr=engine.GetHOCRText(index);confidence.append(engine.MeanTextConf());engine.Clear()
                stream=BytesIO();image.save(stream,format='PDF',resolution=image.width/width*72)
                stream.seek(0);retained.append(stream)
                reader=PdfReader(stream);writer.add_page(reader.pages[0])
                if engine:add_search_text(writer.pages[-1],hocr,image.size)
            finally:image.close()
        writer.add_metadata({'/Producer':'ArchaeoHub local PDF','/Title':safe_name(Path(path).stem)})
        return writer, {'rasterized':True,'ocrConfidence':confidence,'warnings':['Se rasterizaron todas las páginas. Se eliminaron textos originales, formularios, enlaces, adjuntos, capas y firmas. Revisa la legibilidad.'] + (['Texto OCR aproximado en español/inglés: verifica cifras, nombres y orden de lectura.'] if engine else [])},retained
    finally:
        if engine:engine.End()
        document.close()


def transform(paths, options, cancelled=lambda:False, progress=lambda **_:None):
    action=options.get('action')
    if action not in ('merge','split','reorder','rotate','compress','watermark','annotate','redact','ocr'):
        raise ValueError('Operación PDF no compatible.')
    if not paths or len(paths)>32 or (action!='merge' and len(paths)!=1):
        raise ValueError('Selecciona un documento, o hasta 32 para combinar.')
    readers=[checked_reader(path) for path in paths]
    if sum(len(r.pages) for r in readers)>MAX_PAGES:raise ValueError('El lote excede 400 páginas.')
    if action in ('redact','ocr') or (action=='compress' and options.get('quality')=='small'):
        return [rasterize(paths[0],options,cancelled,progress,len(readers[0].pages))]
    count=len(readers[0].pages)
    indices=page_selection(options.get('pages'),count)
    if action=='reorder' and sorted(indices)!=list(range(count)):
        raise ValueError('Reordenar requiere cada página una vez; usa dividir para extraer páginas.')
    groups=[[index] for index in indices] if action=='split' and options.get('separate',False) else [indices]
    results=[]
    for group in groups:
        writer=PdfWriter()
        if action=='merge':
            for reader in readers:writer.append(reader,import_outline=False)
        elif action=='split' or action=='reorder':
            writer.append(readers[0],pages=group,import_outline=False)
        else:writer.clone_document_from_reader(readers[0])
        for index,page in enumerate(writer.pages):
            if cancelled():raise InterruptedError('Operación cancelada. Se conservaron los originales.')
            progress(progress=index/max(1,len(writer.pages)),message=f'Procesando página {index+1} de {len(writer.pages)}…')
            if action=='compress':page.compress_content_streams(level=9)
            if action=='rotate' and index in indices:
                angle=options.get('angle',90)
                if type(angle) is not int or angle not in (90,180,270):raise ValueError('Gira 90, 180 o 270 grados.')
                page.rotate(angle)
            if action in ('watermark','annotate') and index in indices:
                text=options.get('text','').strip()
                if not 1<=len(text)<=500:raise ValueError('Escribe entre 1 y 500 caracteres.')
                note=overlay(page,text,options.get('rect',[.1,.1,.8,.1]),action=='annotate')
                if note:writer.add_annotation(index,note)
        results.append((writer,{'action':action,'warnings':['Las anotaciones se pueden retirar. Para eliminar contenido sensible utiliza Eliminar contenido, que rasteriza el documento.'] if action=='annotate' else []},[]))
    return results


def office_pdf(path, destination, executable=None, cancelled=lambda:False):
    program=executable or shutil.which('soffice') or shutil.which('libreoffice')
    if not program and os.name=='nt':
        candidate=Path(os.environ.get('ProgramFiles',''))/'LibreOffice/program/soffice.com'
        if candidate.is_file():program=str(candidate)
    if not program or not Path(program).is_file():
        raise ValueError('Office a PDF requiere LibreOffice local. Instálalo o configura su ejecutable; no se descargó nada ni se usó una API externa.')
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            if len(archive.infolist())>10000 or sum(e.file_size for e in archive.infolist())>128*1024*1024:raise ValueError('El documento Office expandido excede el límite.')
            for name in archive.namelist():
                if 'vbaproject' in name.lower() or name.lower().startswith('basic/') or '/embeddings/' in name.lower():raise ValueError('La conversión no admite macros ni objetos incrustados. Usa una copia sin contenido activo.')
                if name.endswith('.rels'):
                    tree=ET.fromstring(archive.read(name))
                    for item in tree:
                        if item.get('TargetMode')=='External' and not item.get('Type','').endswith('/hyperlink'):
                            raise ValueError('El documento contiene recursos externos. Usa una copia con imágenes y datos incorporados.')
    with tempfile.TemporaryDirectory(prefix='archaeohub-office-') as temp:
        root=Path(temp);profile=root/'profile';user=profile/'user';user.mkdir(parents=True)
        # Perfil independiente: macros deshabilitadas y actualización automática de enlaces bloqueada.
        (user/'registrymodifications.xcu').write_text('''<?xml version="1.0" encoding="UTF-8"?><oor:items xmlns:oor="http://openoffice.org/2001/registry"><item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop><prop oor:name="DisableMacrosExecution" oor:op="fuse"><value>true</value></prop><prop oor:name="DisableActiveContent" oor:op="fuse"><value>true</value></prop><prop oor:name="BlockUntrustedRefererLinks" oor:op="fuse"><value>true</value></prop></item><item oor:path="/org.openoffice.Office.Writer/Content/Update"><prop oor:name="Link" oor:op="fuse"><value>0</value></prop></item></oor:items>''',encoding='utf-8')
        source=root/('source'+Path(path).suffix.lower());shutil.copyfile(path,source)
        from document_process import WindowsJob
        job=WindowsJob(child_tree=True)
        with (root/'stdout').open('wb') as out,(root/'stderr').open('wb') as err:
            process=subprocess.Popen([str(program),'-env:UserInstallation='+profile.as_uri(),'--headless','--nologo','--nodefault','--norestore','--convert-to','pdf','--outdir',str(root),str(source)],stdin=subprocess.DEVNULL,stdout=out,stderr=err,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0,start_new_session=os.name!='nt')
            started=time.monotonic()
            try:
                job.assign(process)
                while process.poll() is None:
                    if cancelled():raise InterruptedError('Conversión Office cancelada.')
                    if time.monotonic()-started>90:raise ValueError('LibreOffice superó 90 segundos. Revisa el archivo o divídelo.')
                    if (root/'stdout').stat().st_size+(root/'stderr').stat().st_size>1024*1024:raise ValueError('LibreOffice devolvió demasiados mensajes.')
                    time.sleep(.1)
                result=root/'source.pdf'
                if process.returncode or not result.is_file():raise ValueError('LibreOffice no pudo convertir el documento. Revisa su protección y formato.')
                checked_reader(result)
                shutil.copyfile(result,destination)
            finally:
                if os.name!='nt':
                    try:os.killpg(process.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                if process.poll() is None:process.kill();process.wait(timeout=10)
                job.close()
    return {'warnings':['Office se convirtió con LibreOffice local y un perfil aislado. Revisa fuentes, saltos, hojas y páginas; no reproduce siempre el diseño de Microsoft Office.']}
