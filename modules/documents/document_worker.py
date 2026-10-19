"""Lee documentos locales como datos, con OCR opcional y sin ejecutar macros."""
from pathlib import Path
import json
import sys
import zipfile
import re
import os
from xml.etree import ElementTree as ET

MAX_CHARACTERS=2000000
MAX_BATCH_CHARACTERS=4000000

def extract(path, max_characters=MAX_CHARACTERS, options=None, progress=lambda **_: None, cancelled=lambda: False):
    from document_ocr import reading_options
    options=reading_options(options)
    path=Path(path).resolve()
    if not path.is_file() or path.stat().st_size>32*1024*1024:
        raise ValueError(f"No se puede leer {path.name}: máximo 32 MB por documento.")
    suffix=path.suffix.lower();blocks=[];warnings=[];characters=0;ocr_pages=[]
    def append(locator,text,**metadata):
        nonlocal characters
        if not text.strip():return
        characters+=len(text)
        if characters>max_characters:raise ValueError(f"{path.name}: excede {max_characters:,} caracteres; divide el documento. No se ha truncado.".replace(",", "."))
        blocks.append({"locator":locator,"text":text,**metadata})
    if suffix in (".md",".markdown"):
        text=path.read_text(encoding="utf-8-sig")
        append("texto",text)
    elif suffix==".docx":
        with zipfile.ZipFile(path) as archive:
            if len(archive.infolist())>4096 or sum(e.file_size for e in archive.infolist())>64*1024*1024:
                raise ValueError(f"{path.name}: el contenido expandido excede el límite.")
            names=["word/document.xml"]+[n for n in sorted(archive.namelist()) if n.startswith(("word/header","word/footer")) and n.endswith(".xml")]
            names += [n for n in ("word/footnotes.xml","word/endnotes.xml") if n in archive.namelist()]
            namespace="{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            for name in names:
                tree=ET.fromstring(archive.read(name))
                for number,paragraph in enumerate(tree.iter(namespace+"p"),1):
                    text="".join(node.text or "" for node in paragraph.iter(namespace+"t"))
                    append(f"{Path(name).stem} · párr. {number}",text)
    elif suffix==".doc":
        from document_process import read_legacy_word
        text=read_legacy_word(path,cancelled)
        for number,paragraph in enumerate(re.split(r"\n\s*\n",text.strip()),1):
            append(f"Word .doc · párr. {number}",paragraph,method="word-binary")
        warnings.append("Word binario: se extrajo texto sin ejecutar macros. Tablas, diseño y paginación no se reproducen exactamente.")
    elif suffix==".pdf":
        from pypdf import PdfReader
        reader=PdfReader(path)
        if reader.is_encrypted:
            raise ValueError(f"{path.name}: el PDF está protegido. Usa una copia desbloqueada que puedas leer.")
        if len(reader.pages)>500:raise ValueError(f"{path.name}: máximo 500 páginas por PDF.")
        pages=[];native_characters=0
        for number,page in enumerate(reader.pages,1):
            if cancelled():raise InterruptedError("Lectura cancelada. Se conservaron los originales.")
            progress(progress=(.2 if options["ocrMode"]!="off" else 1)*(number-1)/max(1,len(reader.pages)),message=f"Leyendo página {number} de {len(reader.pages)}: {path.name}")
            text="" if options["ocrMode"]=="force" else (page.extract_text() or "")
            native_characters+=len(text)
            if native_characters>max_characters:raise ValueError(f"{path.name}: excede el límite de caracteres; divide el documento. No se ha truncado.")
            pages.append((number,text))
        needed=[number for number,text in pages if not text.strip()]
        if options["ocrMode"]!="off" and needed:
            from document_ocr import PdfOcr, MAX_OCR_PAGES
            if len(needed)>MAX_OCR_PAGES:raise ValueError(f"{path.name}: máximo {MAX_OCR_PAGES} páginas OCR por documento. Divide el PDF; no se truncó.")
            with PdfOcr(path,options["ocrLanguage"],cancelled) as ocr:
                for number,text in pages:
                    if not text.strip():
                        progress(progress=.2+.8*(number-1)/len(pages),message=f"OCR · página {number} de {len(pages)}: {path.name}")
                        text,confidence=ocr.page(number-1)
                        ocr_pages.append(number)
                        if text.strip():append(f"p. {number} · OCR",text,method="ocr",language=options["ocrLanguage"],confidence=confidence)
                        else:warnings.append(f"Página {number} sin texto reconocible mediante OCR; revisa el original.")
                        if text.strip() and confidence<75:warnings.append(f"Página {number}: OCR con baja confianza del motor ({confidence}/100); revisa nombres, cifras y tablas.")
                    else:append(f"p. {number}",text,method="pdf-text")
            warnings.insert(0,f"OCR local aplicado en {len(ocr_pages)} páginas. El reconocimiento puede contener errores; comprueba el original.")
        else:
            for number,text in pages:
                if text.strip():append(f"p. {number}",text,method="pdf-text")
                else:warnings.append(f"Página {number} sin texto extraíble; puede requerir OCR.")
    else:
        raise ValueError(f"{path.name}: admite PDF, Markdown y Word .docx/.doc (97–2003).")
    count=sum(len(block["text"]) for block in blocks)
    if count>max_characters:raise ValueError(f"{path.name}: excede {max_characters:,} caracteres; divide el documento. No se ha truncado.".replace(",", "."))
    if not count:raise ValueError(f"{path.name}: no contiene texto extraíble. Si es un PDF escaneado necesita OCR antes de resumir.")
    progress(progress=1,message=f"Lectura terminada: {path.name}")
    return {"name":path.name,"path":str(path),"characters":count,"blocks":blocks,"warnings":warnings,"ocrPages":ocr_pages}

def dispatch(request, progress=lambda **_: None):
    if request.get("schemaVersion")!=1:raise ValueError("Protocolo de documentos no compatible.")
    paths=request.get("paths",[])
    if not isinstance(paths,list) or not 1<=len(paths)<=16:raise ValueError("Selecciona entre 1 y 16 documentos.")
    from document_ocr import reading_options
    options=reading_options(request.get("reading"))
    cancel=Path(request["cancelFile"]) if request.get("cancelFile") else None
    documents=[]
    for index,path in enumerate(dict.fromkeys(paths)):
        def update(**values):
            progress(progress=(index+values.get("progress",0))/len(paths),message=values.get("message","Leyendo documentos…"))
        documents.append(extract(path,options=options,progress=update,cancelled=lambda:bool(cancel and cancel.exists())))
    if sum(d["characters"] for d in documents)>MAX_BATCH_CHARACTERS:raise ValueError("El conjunto excede 4.000.000 caracteres. Divide el lote; no se ha truncado.")
    return {"documents":documents}

def main():
    if sys.argv[1:]==["--legacy-reader"]:
        from document_process import legacy_child
        return legacy_child()
    protection=None
    try:
        os.environ.setdefault("OMP_THREAD_LIMIT","2")
        from document_process import protect_worker
        protection=protect_worker()
        raw=sys.stdin.buffer.read(1024*1024+1)
        if len(raw)>1024*1024:raise ValueError("Demasiadas rutas en la solicitud.")
        request=json.loads(raw)
        def progress(**values):
            sys.stdout.buffer.write((json.dumps({"type":"progress",**values},ensure_ascii=False)+"\n").encode("utf-8"));sys.stdout.buffer.flush()
        if request.get("op", "").startswith("pdf."):
            from pdf_workbench import dispatch as pdf_dispatch
            result=pdf_dispatch(request,progress)
        elif request.get("op", "").startswith("library."):
            from document_library import analyze, export
            if request.get("schemaVersion")!=1:raise ValueError("Protocolo de biblioteca no compatible.")
            if request["op"]=="library.analyze":result=analyze(request,progress)
            elif request["op"]=="library.export":result=export(request,progress)
            elif request["op"]=="library.enrich":
                from document_analysis import enrich
                result=enrich(request,progress)
            else:raise ValueError("Acción documental no compatible.")
        else:result=dispatch(request,progress if request.get("reportProgress") else lambda **_: None)
        reply={"ok":True,**result};code=0
    except MemoryError:reply={"ok":False,"error":"El lector alcanzó su límite de memoria. Divide el lote o revisa el documento."};code=1
    except Exception as exc:reply={"ok":False,"error":str(exc)};code=1
    sys.stdout.buffer.write((json.dumps(reply,ensure_ascii=False)+"\n").encode("utf-8"));sys.stdout.buffer.flush()
    if protection:protection.close()
    return code

if __name__=="__main__":sys.exit(main())
