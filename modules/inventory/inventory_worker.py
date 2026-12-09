"""Dominio local de inventario. Una solicitud por proceso; SQLite independiente del Hub.

Las filas normalizadas importadas se conservan sin reclasificar. Las exportaciones no sustituyen archivos.
"""
from pathlib import Path
import csv
import hashlib
import io
import json
import math
import re
import os
import sqlite3
import sys
import tempfile
import uuid
import zipfile
from contextlib import contextmanager
from datetime import date, datetime, timezone

CATEGORIES = {'q_arc':'Arcilla','q_arc_coc':'Arcilla cocida','q_cer':'Cerámica',
              'q_ind':'Indeterminado','q_lit':'Lítica','q_const':'Material constructivo',
              'q_muestra':'Muestra','q_vidrio':'Vidrio'}
COLLECTIONS = ['fragmentaria','artefactos','humanos','fauna','botanica','carbon','pendiente']
SCHEMA = 1

# Tipos de unidad del Anexo 2 con casilla propia en los Anexos 3-8 y que no tenían campo.
# Todos son texto libre y opcionales; un registro puede tener varios a la vez.
# (clave, abreviatura, nombre, prefijo que no se repite al rotular)
UNIT_FIELDS = (
    ('sector', 'Sc.', 'Sector', r'sc|sector'),
    ('parcela', 'Pc.', 'Parcela', r'pc|parcela'),
    ('canal', 'C.', 'Canal', r'c|canal'),
    ('suboperacion', 'Subop.', 'Suboperación', r'subop|suboperaci[oó]n'),
    ('sondeo', 'Sd.', 'Sondeo', r'sd|sondeo'),
    ('punteo', 'Pt.', 'Punteo', r'pt|punteo'),
    ('cuadro', 'Cd.', 'Cuadro', r'cd|cuadro'),
    ('estructura', 'Est.', 'Estructura', r'est|estructura'),
    ('monticulo', 'M.', 'Montículo', r'm|mont[ií]culo'),
    ('basamento', 'B.', 'Basamento', r'b|basamento'),
    ('basurero', 'Bas.', 'Basurero', r'bas|basurero'),
    ('conchero', 'Con.', 'Conchero', r'con|conchero'),
    ('fogon', 'Fg.', 'Fogón', r'fg|fog[oó]n'),
    ('hornilla', 'Hn.', 'Hornilla-horno', r'hn|hornilla(?:-horno)?|horno'),
    ('cementerio', 'Cem.', 'Cementerio', r'cem|cementerio'),
    ('rasgo_funerario', 'RF.', 'Rasgo funerario', r'rf|rasgo funerario'),
    ('rasgo_cultural', 'RC.', 'Rasgo cultural', r'rc|rasgo cultural'),
)

# Columnas de los seis formularios oficiales del MNCR (Manual de normas y
# procedimientos para el tratamiento y el manejo de las colecciones
# arqueológicas con contexto, MNCR 2016, Anexos 3-8), transcritas tal cual
# del documento, en el mismo orden. El propio manual (p.55, norma 2) prohíbe
# quitar o agregar casillas a estos formularios porque alimentan las bases de
# datos del MNCR: estas listas no deben alterarse al modificar este archivo.
#
# Cada entrada es (columna, campo) donde "campo" indica de dónde sale el
# valor cuando se puede llenar sin ambigüedad: un nombre de campo del Hub
# (fila o metadata, ver mncr_value), o None cuando el Hub no tiene un dato
# equivalente y la celda debe quedar vacía para completarse a mano en Excel.
# Las columnas de material, naturaleza, partes y clase se marcan con X por
# presencia y nunca reciben cantidades (ver inventory_marks.py y
# docs/INVENTORY.md). Sin marca no es «no hay».
_CONTEXTUAL = [
    ('Coord.',None),('Sc.','sector'),('Pc.','parcela'),('C.','canal'),('Op.','operacion'),
    ('Subop.','suboperacion'),('Sd.','sondeo'),('Pt.','punteo'),('Pz.','pozo'),
    ('Cd.','cuadro'),('Tr.','trinchera'),('Est.','estructura'),('M.','monticulo'),('B.','basamento'),('Bas.','basurero'),
    ('Con.','conchero'),('Fg.','fogon'),('Hn.','hornilla'),('Cem.','cementerio'),('RF.','rasgo_funerario'),('RC.','rasgo_cultural'),
    ('Dentro Art. #',None),('Otro',None),('Nv.','nivel_std'),('Prof.(cm)','profundidad'),
    ('Observaciones','comentarios_laboratorio'),
]
MNCR_FORMS = {
    'fragmentaria': {
        'sheet':'MNCR Anexo 3 - Fragmentarias','fuente':'Anexo 3',
        'columns':[('No. Caja','caja')]+[('Nombre (Monumento)',None),('Clave (Monumento)','site')]
            +[('Año',None)]+_CONTEXTUAL
            +[('Cer.',None),('Lít.',None),('Ad.',None),('Mt.',None),('Vd.',None),('Lz.',None),('Otros',None)]
            +[('Nombre Proyecto','project'),('Excavación',None),('Inventario',None)]
            +[('Investigador',None),('Registrador',None)],
    },
    'artefactos': {
        'sheet':'MNCR Anexo 4 - Artefactuales','fuente':'Anexo 4',
        'columns':[('No. Caja','caja'),('Nombre (Monumento)',None),('Clave (Monumento)','site'),('Año',None),('N° Art.','numero_especimen')]
            +_CONTEXTUAL
            +[('Cer.',None),('Lit.',None),('Co.',None),('Fa.',None),('Au',None),('Cu',None),('Gn',None),('Md.',None),('Vi.',None),('Otro',None)]
            +[('Descripción general','descripcion_especimen'),('Clasificación','clasificacion_especimen'),('Nombre Proyecto','project'),('Excavación',None),('Inventario',None)]
            +[('Investigador',None),('Registrador',None)],
    },
    'humanos': {
        'sheet':'MNCR Anexo 5 - Rest.Óseos Hum.','fuente':'Anexo 5',
        'columns':[('No. Caja','caja'),('Nombre (Monumento)',None),('Clave (Monumento)','site'),('Año',None),('N°. MH.','numero_especimen')]
            +_CONTEXTUAL
            +[('N°. Ind.','numero_individuo'),('Sexo','sexo'),('Edad','edad_estimada'),('Cráneo',None),('Dentales',None),
              ('Extremidades superiores',None),('Extremidades inferiores',None),('Huesos torácicos',None),
              ('Vértebras',None),('Cinturón pélvico',None),('Observaciones (partes anatómicas)',None)]
            +[('Nombre Proyecto','project'),('Excavación',None),('Análisis',None),('Inventario',None)]
            +[('Investigador',None),('Registrador',None),('Analista',None)],
    },
    'fauna': {
        'sheet':'MNCR Anexo 6 - Fauna Vert.Inv.','fuente':'Anexo 6',
        'columns':[('No. Caja','caja'),('Nombre (Monumento)',None),('Clave (Monumento)','site'),('Año',None),('N°. MF','numero_especimen')]
            +_CONTEXTUAL
            +[('Cráneo',None),('Dentales',None),('Extremidades superiores',None),('Extremidades inferiores',None),
              ('Huesos torácicos',None),('Vértebras',None),('Cinturón pélvico',None),('Otros (partes anatómicas)',None)]
            +[('Pez',None),('Anfibio',None),('Reptil',None),('Ave',None),('Mamífero',None)]
            +[('Concha',None),('Observaciones',None),('Científico','nombre_cientifico'),('Común','nombre_comun')]
            +[('Nombre Proyecto','project'),('Excavación',None),('Inventario',None)]
            +[('Investigador',None),('Registrador',None),('Analista',None)],
    },
    'botanica': {
        'sheet':'MNCR Anexo 7 - Muestras Botán.','fuente':'Anexo 7',
        'columns':[('No. Caja','caja'),('Nombre (Monumento)',None),('Clave (Monumento)','site'),('Año',None),('N° MFl.','numero_especimen')]
            +_CONTEXTUAL
            +[('Descripción general','descripcion_especimen'),('Peso (gr.)','peso_g'),('Científico','nombre_cientifico'),('Común','nombre_comun')]
            +[('Nombre Proyecto','project'),('Excavación',None),('Inventario',None)]
            +[('Investigador',None),('Registrador',None),('Analista',None)],
    },
    'carbon': {
        'sheet':'MNCR Anexo 8 - Carbón Vegetal','fuente':'Anexo 8',
        'columns':[('No. Caja','caja'),('Nombre (Monumento)',None),('Clave (Monumento)','site'),('Año',None),
                   ('N°. MC14 (Campo)','numero_especimen'),('N°. MC14 (Laboratorio)','numero_especimen_lab')]
            +_CONTEXTUAL
            +[('Descripción general','descripcion_especimen'),('Peso (gr.)','peso_g'),('Radiometría (Sí)','radiometria_si'),('Radiometría (No)','radiometria_no'),('Resultados','resultados_radiometria')]
            +[('Nombre Proyecto','project'),('Excavación',None),('Inventario',None)]
            +[('Investigador',None),('Registrador',None)],
    },
}
def mncr_value(field,row,metadata):
    # Sólo los campos que el Hub captura sin ambigüedad llegan hasta aquí
    # (ver MNCR_FORMS); el resto queda None y safe_cell lo deja vacío.
    if field is None:return None
    if field=='project':return metadata.get('project')
    if field=='investigator':return metadata.get('investigator') or None
    if field in ('anio','fecha_excavacion'):
        # El manual (p.56) pide las fechas como dd/mm/aaaa.
        try:found=date.fromisoformat(text(row.get('fecha')))
        except ValueError:return None
        return found.year if field=='anio' else found.strftime('%d/%m/%Y')
    if field=='site':return metadata.get('site')
    if field=='profundidad':
        desde,hasta=row.get('prof_desde_cm'),row.get('prof_hasta_cm')
        if desde is None and hasta is None:return None
        if desde is not None and hasta is not None and desde!=hasta:return f'{desde}-{hasta}'
        return desde if desde is not None else hasta
    if field=='radiometria_si':return 'X' if row.get('radiometria')=='Sí' else None
    if field=='radiometria_no':return 'X' if row.get('radiometria')=='No' else None
    return row.get(field)
def mncr_row(collection,row,metadata):
    from inventory_marks import columns,value
    mark=columns(collection);common={'Año':'anio','Excavación':'fecha_excavacion','Investigador':'investigator'}
    result=[];seen=set()
    for name,field in MNCR_FORMS[collection]['columns']:
        # La primera «Otro» es de la información contextual; la de marcas es la que va después.
        again=name in seen;seen.add(name)
        if field is None and name in mark and (name!='Otro' or again):result.append(value(row,mark[name]))
        else:result.append(mncr_value(field or common.get(name),row,metadata))
    return result
MAX_ROWS = 100000

def stamp(): return datetime.now(timezone.utc).isoformat()
def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()
def dumps(value): return json.dumps(value,ensure_ascii=False,allow_nan=False,default=str)
def text(value): return '' if value is None else str(value).strip()
def yes(value): return text(value).lower() in ('sí','si','yes','true','1') or value is True
def number(value, label='Cantidad'):
    if value is None or text(value)=='':return None
    if isinstance(value,bool):raise ValueError(f'{label}: escribe un número, no un booleano.')
    try:n=float(value)
    except (TypeError,ValueError):raise ValueError(f'{label}: valor no numérico: {value}')
    if not math.isfinite(n) or n<0 or n>1e12:raise ValueError(f'{label}: valor fuera de rango.')
    return int(n) if n.is_integer() else n
def count(value,label='Cantidad'):
    n=number(value,label)
    if n is not None and not isinstance(n,int):raise ValueError(f'{label}: el conteo debe ser entero.')
    return n
def cancelled(request):
    if request.get('cancelFile') and Path(request['cancelFile']).exists():raise ValueError('Operación cancelada; no se aplicaron cambios incompletos.')
def emit(value):
    sys.stdout.buffer.write((dumps(value)+'\n').encode('utf-8'));sys.stdout.buffer.flush()
def progress(value,message):emit({'type':'progress','progress':value,'message':message})

@contextmanager
def database(path):
    p=Path(path)
    if not p.is_file() or p.is_symlink():raise ValueError('No se encuentra el inventario seleccionado.')
    con=sqlite3.connect(p,timeout=5)
    try:
        con.execute('PRAGMA foreign_keys=ON')
        if con.execute('PRAGMA application_id').fetchone()[0]!=0x4148494E or con.execute('PRAGMA user_version').fetchone()[0]!=SCHEMA:
            raise ValueError('El archivo no es un inventario compatible de ArchaeoHub.')
        yield con
    finally:con.close()

def create(request):
    p=Path(request['database']);metadata=request.get('metadata',{})
    if not text(metadata.get('project')) or not text(metadata.get('site')):raise ValueError('Indica proyecto y código del sitio.')
    # Reserva exclusiva: nunca inicialices una base arqueológica existente.
    with p.open('xb'):pass
    try:
        con=sqlite3.connect(p)
        try:
            con.executescript('''PRAGMA application_id=1095256398; PRAGMA user_version=1;
            PRAGMA foreign_keys=ON;
            CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
            CREATE TABLE sources(id INTEGER PRIMARY KEY,path TEXT NOT NULL,sha256 TEXT UNIQUE NOT NULL,imported_at TEXT NOT NULL);
            CREATE TABLE contexts(id INTEGER PRIMARY KEY,signature TEXT UNIQUE NOT NULL,data TEXT NOT NULL);
            CREATE TABLE containers(id INTEGER PRIMARY KEY,parent_id INTEGER REFERENCES containers(id),kind TEXT NOT NULL,code TEXT NOT NULL,signature TEXT UNIQUE NOT NULL);
            CREATE TABLE records(id TEXT PRIMARY KEY,context_id INTEGER NOT NULL REFERENCES contexts(id),container_id INTEGER REFERENCES containers(id),source_id INTEGER REFERENCES sources(id),collection TEXT NOT NULL,data TEXT NOT NULL,raw_data TEXT NOT NULL,revision INTEGER NOT NULL);
            CREATE TABLE materials(record_id TEXT REFERENCES records(id),field TEXT NOT NULL,quantity REAL,PRIMARY KEY(record_id,field));
            CREATE TABLE audit(id INTEGER PRIMARY KEY,record_id TEXT NOT NULL,action TEXT NOT NULL,at TEXT NOT NULL,before_data TEXT,after_data TEXT NOT NULL);
            ''')
            con.executemany('INSERT INTO metadata VALUES(?,?)',[(k,dumps(v)) for k,v in metadata.items()])
            con.commit()
        finally:con.close()
    except Exception:
        p.unlink(missing_ok=True);raise
    return snapshot(request)

CONTEXT_FIELDS=('operacion','pozo','contexto','trinchera','unidad','nivel_std','prof_desde_cm','prof_hasta_cm')
def put_materials(con,rid,data):
    con.executemany('INSERT INTO materials VALUES(?,?,?)',[(rid,k,number(v,k)) for k,v in data.items() if k in CATEGORIES or k.startswith('n_')])
def place(con,data,source_id=None):
    """Valida el registro y devuelve su contexto, envase y colección, creándolos si faltan."""
    rid=text(data.get('registro'))
    if not rid or len(rid)>256:raise ValueError('Cada registro requiere un identificador estable de hasta 256 caracteres.')
    for key in ('cantidad_original','cantidad_analisis','suma_desglose',*CATEGORIES):number(data.get(key),key)
    context={k:data.get(k) for k in CONTEXT_FIELDS}
    # Sólo entran con valor: así no cambia la firma de los contextos ya guardados.
    context.update({k:data[k] for k,*_ in UNIT_FIELDS if text(data.get(k))})
    signature=dumps(context)
    con.execute('INSERT OR IGNORE INTO contexts(signature,data) VALUES(?,?)',(signature,signature))
    context_id=con.execute('SELECT id FROM contexts WHERE signature=?',(signature,)).fetchone()[0]
    parent=None;parts=[]
    for kind,field in [('box','caja'),('large_bag','bolsa_grande'),('small_bag','bolsita')]:
        code=text(data.get(field))
        if not code:continue
        parts.append([kind,code]);signature=dumps(parts)
        con.execute('INSERT OR IGNORE INTO containers(parent_id,kind,code,signature) VALUES(?,?,?,?)',(parent,kind,code,signature))
        parent=con.execute('SELECT id FROM containers WHERE signature=?',(signature,)).fetchone()[0]
    collection=data.get('collection_type') or ('artefactos' if yes(data.get('es_artefacto')) else 'pendiente' if source_id else 'fragmentaria')
    if collection not in COLLECTIONS:raise ValueError('Tipo de colección no reconocido.')
    return context_id,parent,collection
def put_record(con,data,raw,source_id=None,revision=1):
    context_id,parent,collection=place(con,data,source_id);rid=text(data.get('registro'))
    from inventory_numbers import check,issued,base,written
    # Lo importado se conserva tal cual; sólo avanza el siguiente número propuesto.
    if source_id is None:check(con,rid,data)
    elif collection=='artefactos':issued(con,base(written(data)))
    con.execute('INSERT INTO records VALUES(?,?,?,?,?,?,?,?)',(rid,context_id,parent,source_id,collection,dumps(data),dumps(raw),revision))
    put_materials(con,rid,data)
    con.execute('INSERT INTO audit(record_id,action,at,after_data) VALUES(?,?,?,?)',(rid,'import' if source_id else 'create',stamp(),dumps(data)))

def update_manual(con,rid,changes):
    """Corrige un registro ingresado a mano conservando su identidad; el valor anterior queda en audit."""
    if not isinstance(changes,dict):raise ValueError('Corrección inválida.')
    row=con.execute('SELECT data,raw_data,source_id,revision FROM records WHERE id=?',(rid,)).fetchone()
    if not row:raise ValueError('No se encuentra el registro que quieres corregir.')
    if row[2] is not None:raise ValueError('Este registro viene de una tabla importada. Corrige la fuente para conservar su procedencia.')
    original=json.loads(row[1])
    from inventory_lab import keep_changes
    current=keep_changes(con,rid,original,changes)
    # Lo ingresado no se reemplaza por lo que cambió después en laboratorio.
    raw={**original,**{k:v for k,v in changes.items() if k not in current}};raw.pop('registro',None)
    data=prepare_manual({**raw,**current,'registro':rid})
    context,container,collection=place(con,data)
    from inventory_numbers import check
    check(con,rid,data,json.loads(row[0]))
    con.execute('UPDATE records SET context_id=?,container_id=?,collection=?,data=?,raw_data=?,revision=? WHERE id=?',(context,container,collection,dumps(data),dumps(raw),row[3]+1,rid))
    con.execute('DELETE FROM materials WHERE record_id=?',(rid,));put_materials(con,rid,data)
    con.execute('INSERT INTO audit(record_id,action,at,before_data,after_data) VALUES(?,?,?,?,?)',(rid,'update',stamp(),row[0],dumps(data)))

def load_source(path):
    p=Path(path)
    if not p.is_file() or p.is_symlink() or p.stat().st_size>64*1024*1024:raise ValueError('Selecciona una fuente local de hasta 64 MB.')
    sha=digest(p)
    if p.suffix.lower()=='.json':
        doc=json.loads(p.read_text(encoding='utf-8-sig'))
        rows=doc.get('inventario') if isinstance(doc,dict) else doc
        headers=doc.get('inv_headers') if isinstance(doc,dict) else None
        if not isinstance(rows,list):raise ValueError('El JSON debe contener inventario normalizado; no se clasifican descripciones automáticamente.')
        if rows and isinstance(rows[0],list):
            if not headers or any(len(row)!=len(headers) for row in rows):raise ValueError('Las filas no coinciden con los encabezados declarados.')
            rows=[dict(zip(headers,row)) for row in rows]
    elif p.suffix.lower() in ('.csv','.xlsx'):
        if p.suffix.lower()=='.xlsx':
            with zipfile.ZipFile(p) as archive:
                if len(archive.infolist())>4096 or sum(x.file_size for x in archive.infolist())>128*1024*1024:
                    raise ValueError('El contenido expandido del Excel supera 128 MB o 4.096 entradas.')
            from openpyxl import load_workbook
            book=load_workbook(p,read_only=True,data_only=False,keep_links=False)
            try:
                sheets=[s for s in book if s.title.lower() in ('inventario','registros')]
                if len(sheets)!=1:raise ValueError('El Excel requiere una hoja Inventario o Registros normalizada. Conserva el original y usa su versión procesada.')
                if sheets[0].max_row>MAX_ROWS+1 or sheets[0].max_column>256:raise ValueError('La hoja supera 100.000 filas o 256 columnas.')
                values=list(sheets[0].values)
                if any(isinstance(x,str) and x.startswith('=') for row in values for x in row):raise ValueError('Hay fórmulas; exporta primero una copia con valores verificados.')
            finally:book.close()
        else:
            values=[]
            with p.open(encoding='utf-8-sig',newline='') as f:
                for row in csv.reader(f):
                    if len(values)>MAX_ROWS or len(row)>256:raise ValueError('El CSV supera 100.000 filas o 256 columnas.')
                    values.append(row)
        if not values:raise ValueError('La tabla está vacía.')
        headers=[text(x) for x in values[0]]
        if len(set(headers))!=len(headers):raise ValueError('Hay encabezados repetidos.')
        rows=[dict(zip(headers,row)) for row in values[1:] if any(x is not None and text(x) for x in row)]
    else:raise ValueError('Importa JSON, CSV o Excel XLSX normalizado.')
    if not rows or len(rows)>MAX_ROWS or any(not isinstance(row,dict) for row in rows):raise ValueError('La fuente debe contener entre 1 y 100.000 registros.')
    if any(len(row)>256 for row in rows):raise ValueError('La fuente supera 256 campos por registro.')
    if any(not {'registro','cantidad_original','cantidad_analisis','usar_analisis'}.issubset(row) for row in rows):
        raise ValueError('Faltan campos normalizados: registro, cantidad_original, cantidad_analisis y usar_analisis. No se inventarán cantidades.')
    if len({text(r['registro']) for r in rows})!=len(rows):raise ValueError('La fuente repite identificadores de registro.')
    if digest(p)!=sha:raise ValueError('La fuente cambió durante la lectura. Revisa nuevamente.')
    return rows,sha

def usable(row):return yes(row.get('usar_analisis')) and not text(row.get('duplicado_de')) and number(row.get('cantidad_analisis')) is not None
def statistics(rows):
    valid=[r for r in rows if usable(r)]
    groups={}
    for row in valid:
        key=tuple(text(row.get(k)) for k in ('operacion','pozo','nivel_std'))
        if key not in groups:groups[key]={'operacion':key[0],'pozo':key[1],'nivel_std':key[2],'cantidad':0,'registros':0,**{k:0 for k in CATEGORIES}}
        item=groups[key];item['cantidad']+=number(row['cantidad_analisis']);item['registros']+=1
        for k in CATEGORIES:item[k]+=number(row.get(k)) or 0
    return {'records':len(rows),'usable':len(valid),'pending':sum('Diferencia' in text(r.get('cantidad_estado')) for r in rows),
            'excluded':len(rows)-len(valid),'duplicates':sum(bool(text(r.get('duplicado_de'))) for r in rows),
            'quantity':sum(number(r['cantidad_analisis']) for r in valid),'categories':{k:sum(number(r.get(k)) or 0 for r in valid) for k in CATEGORIES},
            'groups':list(groups.values())}

def preview(request):
    rows,sha=load_source(request['source']);result=statistics(rows)
    with database(request['database']) as con:
        exists={x[0] for x in con.execute('SELECT id FROM records')}
        result['collisions']=[text(r['registro']) for r in rows if text(r['registro']) in exists][:30]
        result['alreadyImported']=bool(con.execute('SELECT 1 FROM sources WHERE sha256=?',(sha,)).fetchone())
    result.update({'sourceDigest':sha,'source':request['source'],'sample':rows[:5]})
    return result

def import_source(request):
    rows,sha=load_source(request['source'])
    if sha!=request.get('sourceDigest'):raise ValueError('La fuente cambió desde la vista previa. Revísala nuevamente.')
    with database(request['database']) as con,con:
        source=con.execute('INSERT INTO sources(path,sha256,imported_at) VALUES(?,?,?)',(str(Path(request['source']).resolve()),sha,stamp())).lastrowid
        for i,row in enumerate(rows):
            cancelled(request);put_record(con,row,row,source)
            if i%200==0:progress(i/len(rows),'Importando registros sin reclasificar la fuente…')
        cancelled(request)
    return snapshot(request)

# Bitácora de Rescate Arqueológico (BRA): hojas foliadas con líneas numeradas. Es una referencia
# del registro, no parte del contexto, y no tiene casilla en los formularios del MNCR.
def bra_text(value):
    """Una tabla importada puede traer 3.0 donde la bitácora dice 3."""
    if isinstance(value,float) and value.is_integer():value=int(value)
    return text(value)
def bra_lines(value):
    """Líneas escritas como «12», «12-14» o «12, 15»; None si no se pueden interpretar."""
    found=set()
    for part in bra_text(value).split(','):
        match=re.fullmatch(r'\s*(\d{1,6})(?:\s*-\s*(\d{1,6}))?\s*',part)
        if not match:return None
        first=int(match[1]);last=int(match[2] or first)
        if first<1 or last<first or last-first>999:return None
        found.update(range(first,last+1))
    return found
def bra_check(row):
    folio=bra_text(row.pop('bra_folio',None));line=bra_text(row.pop('bra_linea',None))
    if not folio and not line:return
    if not folio:raise ValueError('Indica el folio de la bitácora (BRA) de esa línea.')
    if not re.fullmatch(r'\d{1,6}',folio) or int(folio)<1:raise ValueError('El folio de la BRA es un número entero desde 1.')
    row['bra_folio']=str(int(folio))
    if line:
        if bra_lines(line) is None:raise ValueError('Escribe las líneas de la BRA como 12, 12-14 o 12, 15.')
        row['bra_linea']=re.sub(r'\s*,\s*',', ',re.sub(r'\s*-\s*','-',line))
def bra_reference(row):
    folio=bra_text(row.get('bra_folio'));line=bra_text(row.get('bra_linea'))
    if not folio:return ''
    if not line:return f'BRA folio {folio}'
    return f"BRA folio {folio}, {'líneas' if '-' in line or ',' in line else 'línea'} {line}"
def bra_sheet(rows,withdrawn):
    """Tras folio y línea, el orden de cada renglón de la bitácora (procedimiento MNCR, 7.3.4)."""
    from inventory_explorer import COLLECTION_NAMES,provenance,depth
    from inventory_labels import day
    head=['Folio','Línea(s)','Número de bien o muestra','Tipo de material','Descripción breve','Procedencia','Fecha de recolección',
          'Registro (Hub)','Colección','Caja','Bolsa grande','Bolsita','Cantidad original','Situación']
    def material(row):
        kind=text(row.get('collection_type'))
        if kind!='fragmentaria':return COLLECTION_NAMES.get(kind,kind)
        # Sólo lo contado como presente; no se deduce el material de la descripción.
        counted=row.get('desglose_declarado') or row
        return ', '.join(name for key,name in CATEGORIES.items() if text(counted.get(key)) not in ('','0','0.0'))
    def line(row):
        described=[text(row.get(k)) for k in ('clasificacion_especimen','descripcion_especimen')]
        place=[provenance({**row,'bra_folio':None}),depth(row)]
        return [row.get('bra_folio'),row.get('bra_linea'),row.get('numero_especimen'),material(row),' · '.join(x for x in described if x),
                ' · '.join(x for x in place if x),day(row.get('fecha')),row.get('registro'),row.get('collection_type'),
                row.get('caja'),row.get('bolsa_grande'),row.get('bolsita'),row.get('cantidad_original'),withdrawn.get(row.get('registro'))]
    def order(row):
        folio=bra_text(row.get('bra_folio'));lines=bra_lines(row.get('bra_linea')) or {0}
        return (int(folio) if folio.isdecimal() else 0,folio,min(lines),text(row.get('registro')))
    return head,[line(r) for r in sorted((r for r in rows if text(r.get('bra_folio'))),key=order)]

def prepare_manual(data):
    row=dict(data);row['registro']=text(row.get('registro')) or 'manual:'+str(uuid.uuid4())
    if not text(row.get('operacion')):raise ValueError('Indica la operación del contexto.')
    collection=row.get('collection_type','fragmentaria');row['collection_type']=collection
    for k in ('prof_desde_cm','prof_hasta_cm'):row[k]=number(row.get(k),k)
    if row['prof_desde_cm'] is not None and row['prof_hasta_cm'] is not None and row['prof_desde_cm']>row['prof_hasta_cm']:raise ValueError('La profundidad desde debe ser menor o igual a hasta (cm).')
    if text(row.get('fecha')):
        try:date.fromisoformat(row['fecha'])
        except ValueError:raise ValueError('Usa la fecha AAAA-MM-DD.')
    for k,*_ in UNIT_FIELDS:
        value=text(row.pop(k,None))
        if value:row[k]=value
    bra_check(row)
    from inventory_marks import clean
    clean(row)
    for k in CATEGORIES:row[k]=count(row.get(k),CATEGORIES[k])
    original=count(row.get('cantidad_original'));values=[v for k,v in row.items() if k in CATEGORIES and v is not None]
    described=sum(values) if values else None
    row.update(cantidad_original=original,suma_desglose=described,diferencia=None if original is None or described is None else described-original)
    if collection!='fragmentaria':
        # Las colecciones especializadas conservan sus atributos y unidades; el material no se infiere automáticamente.
        usable_quantity=original if original is not None else None
        state='Conteo declarado' if usable_quantity is not None else 'Pendiente de conteo'
    elif described is None:usable_quantity=None;state='Pendiente de desglose'
    elif original is None:usable_quantity=described;state='Cantidad derivada de desglose explícito'
    elif original==described:usable_quantity=original;state='Coincide'
    else:usable_quantity=None;state='Diferencia de cantidad'
    if text(row.get('duplicado_de')):usable_quantity=None;state='Duplicado de artefacto'
    row['cantidad_estado']=state;row['cantidad_analisis']=usable_quantity;row['usar_analisis']='Sí' if usable_quantity is not None else 'No'
    # Las cantidades descritas se conservan aunque no sean utilizables.
    row['desglose_declarado']={k:row[k] for k in CATEGORIES}
    if usable_quantity is None:
        for k in CATEGORIES:row[k]=None
    return row

def add(request):
    location=request['record'].pop('ubicacion_fisica',None)
    row=prepare_manual(request['record'])
    with database(request['database']) as con,con:
        cancelled(request)
        if text(row.get('duplicado_de')) and not con.execute('SELECT 1 FROM records WHERE id=?',(row['duplicado_de'],)).fetchone():raise ValueError('El registro original del duplicado no existe en este inventario.')
        put_record(con,row,request['record'])
        if location:
            from inventory_forms import initialize,set_record_location
            initialize(con);set_record_location(con,row['registro'],location)
        cancelled(request)
    return snapshot(request)

def row_card(row):
    """Texto de una fila de la lista. Sólo para mostrar: no se guarda ni se busca."""
    from inventory_explorer import COLLECTION_NAMES,blank,depth,provenance,row_title
    collection=row.get('collection_type');kind=COLLECTION_NAMES.get(collection,'')
    place=' · '.join(x for x in (provenance(row),depth(row)) if x)
    own='' if blank(row.get('numero_especimen')) and blank(row.get('descripcion_especimen')) else row_title(collection,row)
    boxes=' / '.join(f'{name} {row[key]}' for name,key in (('Caja','caja'),('Bolsa','bolsa_grande'),('Bolsita','bolsita')) if not blank(row.get(key)))
    # El identificador generado por el programa no le dice nada a nadie; el de una tabla importada sí.
    rid=text(row.get('registro'));rid='' if rid.startswith('manual:') else rid
    title=own or place or rid or kind or 'Sin contexto registrado'
    return {'title':title,
            'detail':' · '.join(x for x in (kind,place if own else '') if x),
            'note':' · '.join(x for x in (boxes,'' if rid==title else rid,text(row.get('cantidad_estado'))) if x)}

def snapshot(request):
    with database(request['database']) as con:
        rows=[json.loads(x[0]) for x in con.execute('SELECT data FROM records ORDER BY rowid')]
        metadata={k:json.loads(v) for k,v in con.execute('SELECT key,value FROM metadata')}
        containers={kind:n for kind,n in con.execute('WITH RECURSIVE used(id) AS (SELECT container_id FROM records WHERE container_id IS NOT NULL UNION SELECT c.parent_id FROM containers c JOIN used u ON c.id=u.id WHERE c.parent_id IS NOT NULL) SELECT kind,COUNT(*) FROM containers WHERE id IN (SELECT id FROM used) GROUP BY kind')}
    stats=statistics(rows);numbering=None
    if metadata.get('artifact_numbering'):
        from inventory_numbers import next_number
        with database(request['database']) as con:numbering=next_number(con)
    query=text(request.get('query')).casefold();pending=request.get('pendingOnly',False)
    shown=[r for r in rows if (not query or query in dumps(r).casefold()) and (not pending or not usable(r))]
    page=max(0,int(request.get('page',0)));page_size=100
    return {'database':request['database'],'metadata':metadata,'stats':stats,'containers':containers,'rows':shown[page*page_size:(page+1)*page_size],
            'cards':[row_card(r) for r in shown[page*page_size:(page+1)*page_size]],
            'filtered':len(shown),'nextArtifact':numbering,'page':page,'pages':max(1,math.ceil(len(shown)/page_size))}

def safe_cell(value):
    if isinstance(value,(dict,list)):return dumps(value)
    if isinstance(value,str) and value.lstrip().startswith(('=','+','-','@','＝','＋','－','＠')):return "'"+value
    return value

def export(request):
    output=Path(request['output']);fmt=output.suffix.lower()
    if fmt not in ('.csv','.xlsx'):raise ValueError('Exporta CSV o Excel XLSX.')
    with database(request['database']) as con:
        rows=[json.loads(x[0]) for x in con.execute('SELECT data FROM records ORDER BY rowid')]
        metadata={k:json.loads(v) for k,v in con.execute('SELECT key,value FROM metadata')}
        sources=list(con.execute('SELECT path,sha256,imported_at FROM sources'))
        from inventory_lab import export_sheets,not_delivered,stale_weights
        from inventory_captures import export_sheets as capture_sheets
        laboratory=export_sheets(con)+capture_sheets(con,request['database']);withdrawn=not_delivered(con)
        stale=stale_weights(con)-set(withdrawn)
        from inventory_numbers import export_sheets as number_sheets
        renumbered=number_sheets(con)
        from inventory_labels import settings_of
        investigator=settings_of(con)['investigator']
    if not rows:raise ValueError('No hay registros para exportar.')
    headers=list(dict.fromkeys(k for row in rows for k in row));stats=statistics(rows)
    # Reserva exclusiva de salida y archivo temporal propio: la cancelación o el error sólo elimina nuestra reserva.
    with output.open('xb'):pass
    temp=None
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent,suffix=fmt,delete=False) as f:temp=Path(f.name)
        if fmt=='.csv':
            with temp.open('w',encoding='utf-8-sig',newline='') as f:
                writer=csv.writer(f);writer.writerow([safe_cell(h) for h in headers])
                for row in rows:cancelled(request);writer.writerow([safe_cell(row.get(k)) for k in headers])
        else:
            from openpyxl import Workbook
            from openpyxl.styles import Font,PatternFill,Alignment
            from openpyxl.utils import get_column_letter
            book=Workbook();book.remove(book.active)
            def sheet(name,head,values):
                ws=book.create_sheet(name);ws.append([safe_cell(h) for h in head])
                for row in values:cancelled(request);ws.append([safe_cell(v) for v in row])
                ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
                for cell in ws[1]:cell.font=Font(bold=True,color='FFFFFF');cell.fill=PatternFill('solid',fgColor='12685F');cell.alignment=Alignment(wrap_text=True)
                ws.row_dimensions[1].height=32
                for i,h in enumerate(head,1):ws.column_dimensions[get_column_letter(i)].width=min(38,max(14,len(h)+2))
            sheet('Resumen',['Indicador','Valor'],[(k,stats[k]) for k in ('records','usable','excluded','pending','duplicates','quantity')]+[(k,v) for k,v in CATEGORIES.items()]+[('Nota','Las cantidades analíticas excluyen pendientes y duplicados. No equivale a formulario oficial MNCR.')])
            group_headers=['operacion','pozo','nivel_std','registros','cantidad',*CATEGORIES]
            sheet('Analisis',group_headers,[[r.get(k) for k in group_headers] for r in stats['groups']])
            sheet('Inventario',headers,[[r.get(k) for k in headers] for r in rows])
            sheet('Pendientes',headers,[[r.get(k) for k in headers] for r in rows if not usable(r)])
            sheet('Procedencia',['Ruta','SHA256','Fecha de importación'],sources)
            sheet('Proyecto',['Campo','Valor'],list(metadata.items()))
            for collection,form in MNCR_FORMS.items():
                # Lo que salió o no está en el laboratorio no se prepara para entregar.
                matching=[r for r in rows if r.get('collection_type')==collection and r.get('registro') not in withdrawn]
                head=[c for c,_ in form['columns']]
                sheet(form['sheet'],head,[mncr_row(collection,{**r,'peso_g':None} if r.get('registro') in stale else r,{**metadata,'investigator':investigator}) for r in matching])
            correspondencia=[[r.get('registro'),r.get('collection_type')] for r in rows if r.get('collection_type') in MNCR_FORMS and r.get('registro') not in withdrawn]
            sheet('MNCR - Correspondencia',['Registro (Hub)','Colección'],correspondencia)
            from inventory_marks import missing
            review=[[r.get('registro'),r.get('collection_type'),', '.join(found)] for r in rows
                    if r.get('collection_type') in MNCR_FORMS and r.get('registro') not in withdrawn and (found:=missing(r))]
            if review:sheet('MNCR - Por revisar',['Registro (Hub)','Colección','Conviene completar'],review)
            bra_head,bra_rows=bra_sheet(rows,withdrawn)
            # Hoja propia del Hub: los formularios oficiales no admiten columnas nuevas.
            if bra_rows:sheet('Bitácora BRA',bra_head,bra_rows)
            for name,head,values in renumbered+laboratory:sheet(name,head,values)
            if withdrawn:sheet('Laboratorio - Fuera',['Registro','Situación'],list(withdrawn.items()))
            # Un peso anterior a una salida parcial no se entrega como vigente.
            stale={r['registro'] for r in rows if r.get('registro') in stale and text(r.get('peso_g'))}
            if stale:sheet('Laboratorio - Peso por revisar',['Registro','Aviso'],[[r,'Salió una parte: anota el nuevo peso en «Laboratorio». La casilla MNCR queda vacía.'] for r in sorted(stale)])
            sheet('MNCR - Notas',['Aviso'],[
                ['Columnas transcritas de Manual de normas y procedimientos para el tratamiento y el manejo de las colecciones arqueológicas con contexto, MNCR 2016, Anexos 3-8, en el mismo orden. El manual (p.55) prohíbe quitar o agregar columnas: no las alteres antes de entregar.'],
                ['Sólo se completan automáticamente los campos que el Hub registra sin ambigüedad (operación y demás tipos de unidad del Anexo 2, nivel, profundidad, caja, proyecto, código de sitio, observaciones de laboratorio). Todo lo demás queda en blanco a propósito: vacío no es cero, y el Hub no inventa cantidades ni reclasifica materiales (ver docs/INVENTORY.md).'],
                ['Las casillas de material, naturaleza, partes anatómicas y clase se marcan con X por presencia (pp.56-57). En fragmentaria, Cer./Lít./Vd. salen también de lo contado; las demás sólo si alguien las marcó. "MNCR - Por revisar" avisa lo que falta; no es un requisito oficial.'],
                ['"MNCR - Correspondencia" conecta cada fila con su registro del Hub para revisarla; esa hoja no es parte del formulario oficial.'],
                ['Esto prepara datos; no certifica conformidad ni recepción. El MNCR revisa y valida cada entrega.']])
            book.save(temp);book.close()
        cancelled(request);os.replace(temp,output);temp=None
    except Exception:
        output.unlink(missing_ok=True);raise
    finally:
        if temp:temp.unlink(missing_ok=True)
    return {'output':str(output),'sha256':digest(output),'records':len(rows),'stats':stats}

def dispatch(request):
    if str(request.get('op','')).startswith('explore.'):
        cancelled(request)
        from inventory_explorer import dispatch as dispatch_explorer
        try:return dispatch_explorer(request)
        except sqlite3.OperationalError as exc:
            cancelled(request)
            raise ValueError('No se pudo consultar el inventario. Revisa que el archivo esté disponible y sin bloquear.') from exc
    if str(request.get('op','')).startswith('captures.'):
        from inventory_captures import dispatch as dispatch_captures
        try:return dispatch_captures(request)
        except OSError as exc:raise ValueError('No se pudo leer o copiar un archivo. Revisa que esté disponible y que haya permiso en la carpeta del inventario.') from exc
    if str(request.get('op','')).startswith('numbers.'):
        cancelled(request)
        from inventory_numbers import dispatch as dispatch_numbers
        return dispatch_numbers(request)
    if str(request.get('op','')).startswith('lab.'):
        cancelled(request)
        from inventory_lab import dispatch as dispatch_lab
        try:return dispatch_lab(request)
        except sqlite3.IntegrityError as exc:raise ValueError('El cambio choca con otro dato del inventario. No se aplicó nada.') from exc
    if str(request.get('op','')).startswith(('forms.','labels.')):
        cancelled(request)
        from inventory_forms import dispatch as dispatch_forms
        try:return dispatch_forms(request)
        except sqlite3.IntegrityError as exc:raise ValueError('El identificador ya existe o la vinculación no es válida. No se aplicaron cambios.') from exc
    operations={'create':create,'open':snapshot,'list':snapshot,'preview':preview,'import':import_source,'add':add,'export':export}
    if request.get('op') not in operations:raise ValueError('Operación de inventario no compatible.')
    cancelled(request)
    try:return operations[request['op']](request)
    except sqlite3.IntegrityError as exc:raise ValueError('Importación duplicada o identificador ya utilizado. No se aplicaron cambios.') from exc

def main():
    try:
        request=json.loads(sys.stdin.buffer.read(2*1024*1024+1));result=dispatch(request)
        emit({'ok':True,'result':result})
    except Exception as exc:emit({'ok':False,'error':str(exc)})
if __name__=='__main__':main()
