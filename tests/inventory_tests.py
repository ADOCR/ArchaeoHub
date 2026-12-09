from pathlib import Path
import unittest,tempfile,sys,json,sqlite3
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'modules/inventory'))
import inventory_worker as w
import inventory_forms as frm
TEMPLATES=Path(__file__).resolve().parents[1]/'resources/form-templates'
class InventoryTests(unittest.TestCase):
 def test_untrusted_headers_remain_literal_in_exports(self):
  import csv
  from openpyxl import load_workbook
  self.request('add',record={'operacion':'2','q_cer':3,'=1+1':'literal','comentarios':'＠SUM(1)'})
  for extension in ('csv','xlsx'):
   path=self.root/('safe.'+extension);self.request('export',output=str(path))
   if extension=='csv':
    with path.open(encoding='utf-8-sig',newline='') as f:values=list(csv.reader(f))
    self.assertIn("'=1+1",values[0]);self.assertNotIn('=1+1',values[0])
   else:
    book=load_workbook(path,data_only=False)
    self.assertFalse(any(c.data_type=='f' for sheet in book for row in sheet for c in row));book.close()
  self.assertIn('=1+1',self.request('open')['rows'][0])
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.db=self.root/'Inventario.ahinv'
  w.create({'database':str(self.db),'metadata':{'project':'Sintético','site':'QA'}})
 def tearDown(self):self.tmp.cleanup()
 def request(self,op,**kw):return w.dispatch({'database':str(self.db),'op':op,**kw})
 def source(self,rows):
  p=self.root/'source.json';p.write_text(json.dumps({'inventario':rows}),encoding='utf-8');return str(p)
 def test_row_cards_lead_with_what_people_recognize(self):
  self.request('add',record={'operacion':'1','cuadro':'3','nivel_std':'2','q_cer':1,'caja':'7'})
  result=self.request('add',record={'operacion':'1','collection_type':'artefactos','numero_especimen':'12','cantidad_original':1})
  plain,artifact=result['cards']
  self.assertEqual(plain['title'],'Op. 1 · Cuadro 3 · Nivel 2');self.assertNotIn('Pozo',plain['title']+plain['detail'])
  self.assertEqual(plain['detail'],'Fragmentaria');self.assertEqual(plain['note'],'Caja 7 · Cantidad derivada de desglose explícito')
  self.assertEqual(artifact['title'],'Artefacto 12');self.assertEqual(artifact['detail'],'Artefactos · Op. 1')
  self.assertNotIn('manual:',json.dumps(result['cards']))
  # El texto de la fila no entra en el registro guardado ni en la búsqueda.
  self.assertNotIn('title',result['rows'][0]);self.assertEqual(self.request('open',query='Cuadro 3')['rows'],[])
 def test_row_card_keeps_imported_identifier(self):
  card=w.row_card({'registro':'LS-001','cantidad_estado':'Coincide'})
  self.assertEqual(card['title'],'LS-001');self.assertEqual(card['note'],'Coincide')
  placed=w.row_card({'registro':'LS-002','operacion':'1'})
  self.assertEqual(placed['title'],'Op. 1');self.assertEqual(placed['note'],'LS-002')
  self.assertEqual(w.row_card({'registro':'manual:x'})['title'],'Sin contexto registrado')
 def test_mismatch_null_not_zero(self):
  result=self.request('add',record={'operacion':'2','cantidad_original':10,'q_cer':8})
  row=result['rows'][0];self.assertEqual(row['cantidad_original'],10);self.assertEqual(row['diferencia'],-2);self.assertIsNone(row['cantidad_analisis']);self.assertIsNone(row['q_cer']);self.assertEqual(row['desglose_declarado']['q_cer'],8);self.assertEqual(result['stats']['quantity'],0)
 def test_derive_only_explicit_breakdown(self):
  result=self.request('add',record={'operacion':'2','q_cer':0,'q_lit':4,'nivel_std':'2-3'})
  row=result['rows'][0];self.assertEqual(row['cantidad_analisis'],4);self.assertIsNone(row['cantidad_original']);self.assertIsNone(row['prof_desde_cm']);self.assertEqual(row['nivel_std'],'2-3')
 def test_original_without_breakdown_remains_pending(self):
  self.assertIsNone(self.request('add',record={'operacion':'2','cantidad_original':4})['rows'][0]['cantidad_analisis'])
 def test_container_counts_are_distinct(self):
  for _ in range(2):result=self.request('add',record={'operacion':'2','q_cer':3,'caja':'01','bolsa_grande':'A','bolsita':'1'})
  self.assertEqual(result['containers'],{'box':1,'large_bag':1,'small_bag':1});self.assertEqual(result['stats']['quantity'],6)
 def test_preview_no_write_duplicate_rollback(self):
  rows=[{'registro':'R1','cantidad_original':7,'cantidad_analisis':7,'usar_analisis':'Sí','q_cer':7}]
  src=self.source(rows);p=self.request('preview',source=src);self.assertEqual(self.request('open')['stats']['records'],0)
  self.request('import',source=src,sourceDigest=p['sourceDigest'])
  with self.assertRaises(ValueError):self.request('import',source=src,sourceDigest=p['sourceDigest'])
  self.assertEqual(self.request('open')['stats']['quantity'],7)
 def test_import_collision_rolls_back_all_rows(self):
  self.request('add',record={'registro':'R1','operacion':'2','q_cer':7})
  src=self.source([{'registro':rid,'cantidad_original':2,'cantidad_analisis':2,'usar_analisis':'Sí'} for rid in ['R2','R1']]);p=self.request('preview',source=src)
  self.assertEqual(p['collisions'],['R1'])
  with self.assertRaises(ValueError):self.request('import',source=src,sourceDigest=p['sourceDigest'])
  self.assertEqual(self.request('open')['stats']['records'],1)
 def test_changed_source_refused(self):
  src=self.source([{'registro':'R','cantidad_original':1,'cantidad_analisis':1,'usar_analisis':'Sí'}]);p=self.request('preview',source=src);Path(src).write_text('[]')
  with self.assertRaises(ValueError):self.request('import',source=src,sourceDigest=p['sourceDigest'])
  self.assertEqual(self.request('open')['stats']['records'],0)
 def test_cancel_rollback_and_export_cleanup(self):
  self.request('add',record={'operacion':'2','q_cer':2});flag=self.root/'cancel';flag.touch();output=self.root/'cancelled.csv'
  with self.assertRaises(ValueError):self.request('export',output=str(output),cancelFile=str(flag))
  self.assertFalse(output.exists())
 def test_no_clobber(self):
  before=w.digest(self.db)
  with self.assertRaises(FileExistsError):w.create({'database':str(self.db),'metadata':{'site':'X','project':'Y'}})
  self.assertEqual(before,w.digest(self.db));self.request('add',record={'operacion':'2','q_cer':2});out=self.root/'existing.csv';out.write_text('USER')
  with self.assertRaises(FileExistsError):self.request('export',output=str(out))
  self.assertEqual(out.read_text(),'USER')
 def test_excel_roundtrip_safe_text(self):
  self.request('add',record={'operacion':'2','q_cer':2,'comentarios_laboratorio':'=1+1','pozo':'001'})
  out=self.root/'Analysis.xlsx';self.request('export',output=str(out));from openpyxl import load_workbook
  book=load_workbook(out,data_only=False);sheet=book['Inventario'];rows=list(sheet.values);data=dict(zip(rows[0],rows[1]));self.assertEqual(data['pozo'],'001');self.assertEqual(data['comentarios_laboratorio'],"'=1+1");book.close()
  source_hash=w.digest(out);p=self.request('preview',source=str(out));self.assertEqual(p['quantity'],2);self.assertEqual(w.digest(out),source_hash)
 def test_invalid_depth_count_date(self):
  for fields in ({'q_cer':1.5},{'prof_desde_cm':40,'prof_hasta_cm':20},{'fecha':'ayer'},{'q_cer':-1}):
   with self.assertRaises(ValueError):self.request('add',record={'operacion':'2',**fields})
  self.assertEqual(self.request('open')['stats']['records'],0)
 def test_duplicate_excluded_and_preserved(self):
  src=self.source([{'registro':'A','cantidad_original':3,'cantidad_analisis':3,'usar_analisis':'Sí'}, {'registro':'B','cantidad_original':3,'cantidad_analisis':3,'usar_analisis':'Sí','duplicado_de':'A'}]);p=self.request('preview',source=src);self.assertEqual(p['quantity'],3);self.assertEqual(p['duplicates'],1)
 def test_unrecognized_database_read_only(self):
  other=self.root/'other.sqlite';con=sqlite3.connect(other);con.execute('create table important(data)');con.close();before=w.digest(other)
  with self.assertRaises(ValueError):w.snapshot({'database':str(other)})
  self.assertEqual(before,w.digest(other))
 def test_excel_expansion_limit_before_parser(self):
  import zipfile
  p=self.root/'Oversized.xlsx'
  with zipfile.ZipFile(p,'w') as archive:
   for i in range(4097):archive.writestr(str(i),'')
  with self.assertRaisesRegex(ValueError,'expandido'):self.request('preview',source=str(p))
 def test_mncr_sheet_names_fit_excel_limit(self):
  # Excel corta o advierte con nombres de más de 31 caracteres; ya pasó una vez aquí.
  for form in w.MNCR_FORMS.values():self.assertLessEqual(len(form['sheet']),31,form['sheet'])
 def test_mncr_columns_match_manual_anexos_3_a_8(self):
  # Transcripción verificada del manual MNCR 2016 (pp.55-58, Anexos 3-8); el propio
  # manual (p.55, norma 2) prohíbe quitar o agregar columnas a estos formularios.
  contextual=['Coord.','Sc.','Pc.','C.','Op.','Subop.','Sd.','Pt.','Pz.','Cd.','Tr.','Est.','M.','B.','Bas.','Con.','Fg.','Hn.','Cem.','RF.','RC.','Dentro Art. #','Otro','Nv.','Prof.(cm)','Observaciones']
  self.assertEqual([c for c,_ in w.MNCR_FORMS['fragmentaria']['columns']],
   ['No. Caja','Nombre (Monumento)','Clave (Monumento)','Año']+contextual+['Cer.','Lít.','Ad.','Mt.','Vd.','Lz.','Otros','Nombre Proyecto','Excavación','Inventario','Investigador','Registrador'])
  self.assertEqual([c for c,_ in w.MNCR_FORMS['artefactos']['columns']],
   ['No. Caja','Nombre (Monumento)','Clave (Monumento)','Año','N° Art.']+contextual+['Cer.','Lit.','Co.','Fa.','Au','Cu','Gn','Md.','Vi.','Otro','Descripción general','Clasificación','Nombre Proyecto','Excavación','Inventario','Investigador','Registrador'])
  self.assertEqual([c for c,_ in w.MNCR_FORMS['humanos']['columns']],
   ['No. Caja','Nombre (Monumento)','Clave (Monumento)','Año','N°. MH.']+contextual+['N°. Ind.','Sexo','Edad','Cráneo','Dentales','Extremidades superiores','Extremidades inferiores','Huesos torácicos','Vértebras','Cinturón pélvico','Observaciones (partes anatómicas)','Nombre Proyecto','Excavación','Análisis','Inventario','Investigador','Registrador','Analista'])
  self.assertEqual([c for c,_ in w.MNCR_FORMS['fauna']['columns']],
   ['No. Caja','Nombre (Monumento)','Clave (Monumento)','Año','N°. MF']+contextual+['Cráneo','Dentales','Extremidades superiores','Extremidades inferiores','Huesos torácicos','Vértebras','Cinturón pélvico','Otros (partes anatómicas)','Pez','Anfibio','Reptil','Ave','Mamífero','Concha','Observaciones','Científico','Común','Nombre Proyecto','Excavación','Inventario','Investigador','Registrador','Analista'])
  self.assertEqual([c for c,_ in w.MNCR_FORMS['botanica']['columns']],
   ['No. Caja','Nombre (Monumento)','Clave (Monumento)','Año','N° MFl.']+contextual+['Descripción general','Peso (gr.)','Científico','Común','Nombre Proyecto','Excavación','Inventario','Investigador','Registrador','Analista'])
  self.assertEqual([c for c,_ in w.MNCR_FORMS['carbon']['columns']],
   ['No. Caja','Nombre (Monumento)','Clave (Monumento)','Año','N°. MC14 (Campo)','N°. MC14 (Laboratorio)']+contextual+['Descripción general','Peso (gr.)','Radiometría (Sí)','Radiometría (No)','Resultados','Nombre Proyecto','Excavación','Inventario','Investigador','Registrador'])
 def test_mncr_export_routes_by_collection_and_fills_only_unambiguous_fields(self):
  self.request('add',record={'operacion':'2','pozo':'P1','nivel_std':'1-2','prof_desde_cm':10,'prof_hasta_cm':20,
   'caja':'C-01','comentarios_laboratorio':'Hallazgo cerca de muro','collection_type':'fragmentaria','q_cer':5})
  self.request('add',record={'operacion':'3','trinchera':'T1','collection_type':'humanos'})
  self.request('add',record={'operacion':'4','collection_type':'fauna'})
  self.request('add',record={'operacion':'5','collection_type':'pendiente'})
  out=self.root/'mncr.xlsx';self.request('export',output=str(out))
  from openpyxl import load_workbook
  book=load_workbook(out)
  frag=book['MNCR Anexo 3 - Fragmentarias'];self.assertEqual(frag.max_row,2)
  headers=[c.value for c in frag[1]];values=dict(zip(headers,[c.value for c in frag[2]]))
  self.assertEqual(values['No. Caja'],'C-01');self.assertEqual(values['Clave (Monumento)'],'QA')
  self.assertEqual(values['Op.'],'2');self.assertEqual(values['Pz.'],'P1');self.assertEqual(values['Nv.'],'1-2')
  self.assertEqual(values['Prof.(cm)'],'10-20');self.assertEqual(values['Observaciones'],'Hallazgo cerca de muro')
  self.assertEqual(values['Nombre Proyecto'],'Sintético')
  # El manual (p.56) pide marcar la presencia: hay cerámica contada y va una X, no la cantidad.
  self.assertEqual(values['Cer.'],'X');self.assertIsNone(values['Lít.']);self.assertIsNone(values['Ad.']);self.assertIsNone(values['Sc.']);self.assertIsNone(values['Tr.'])
  # Un registro humano usa su propia hoja, y trinchera cae en Tr., no en Pz.
  hum=book['MNCR Anexo 5 - Rest.Óseos Hum.'];self.assertEqual(hum.max_row,2)
  humVals=dict(zip([c.value for c in hum[1]],[c.value for c in hum[2]]))
  self.assertEqual(humVals['Op.'],'3');self.assertEqual(humVals['Tr.'],'T1');self.assertIsNone(humVals.get('Pz.'))
  self.assertIsNone(humVals['Sexo']);self.assertIsNone(humVals['Edad'])
  # La fauna no aparece en la hoja de humanos ni viceversa.
  fauna=book['MNCR Anexo 6 - Fauna Vert.Inv.'];self.assertEqual(fauna.max_row,2)
  # Un registro pendiente (sin clasificar) no aparece en ninguna hoja MNCR ni en la correspondencia.
  # Las colecciones sin registros todavía quedan con sólo su encabezado, no con una fila vacía.
  with_rows={'fragmentaria','humanos','fauna'}
  for collection,form in w.MNCR_FORMS.items():self.assertEqual(book[form['sheet']].max_row,2 if collection in with_rows else 1)
  correspondencia=book['MNCR - Correspondencia'];self.assertEqual(correspondencia.max_row,4)
  colecciones=[row[1] for row in correspondencia.iter_rows(min_row=2,values_only=True)]
  self.assertEqual(sorted(colecciones),['fauna','fragmentaria','humanos'])
  book.close()
 def test_mncr_sheets_neutralize_formulas(self):
  self.request('add',record={'operacion':'=HOY()','collection_type':'humanos'})
  out=self.root/'formula.xlsx';self.request('export',output=str(out))
  from openpyxl import load_workbook
  book=load_workbook(out,data_only=False)
  ws=book['MNCR Anexo 5 - Rest.Óseos Hum.']
  self.assertFalse(any(c.data_type=='f' for row in ws for c in row))
  book.close()
 def test_specialized_intake_templates_validate_against_the_forms_engine(self):
  for name in ('artefactos','humanos','fauna','botanica','carbon'):
   schema=json.loads((TEMPLATES/f'{name}-intake.json').read_text(encoding='utf-8'))
   validated=frm.validate_schema(schema)
   self.assertTrue(validated['createMaterial'])
   fixed=next(f for f in validated['fields'] if f.get('mapping')=='collection_type')
   self.assertEqual(fixed['options'],[name])
 def test_collection_type_mapping_requires_a_fixed_required_unconditional_select(self):
  base={'schemaVersion':1,'title':'T','slug':'t','createMaterial':True,'fields':[
   {'id':'op','type':'text','label':'Operación','required':True,'mapping':'operacion'}]}
  def schema_with(field):return {**base,'fields':base['fields']+[field]}
  with self.assertRaises(ValueError):frm.validate_schema(schema_with({'id':'c','type':'text','label':'Colección','required':True,'mapping':'collection_type'}))
  with self.assertRaises(ValueError):frm.validate_schema(schema_with({'id':'c','type':'select','label':'Colección','required':True,'options':['pendiente'],'mapping':'collection_type'}))
  with self.assertRaises(ValueError):frm.validate_schema(schema_with({'id':'c','type':'select','label':'Colección','required':False,'options':['fauna'],'mapping':'collection_type'}))
  ok=frm.validate_schema(schema_with({'id':'c','type':'select','label':'Colección','required':True,'options':['fauna'],'mapping':'collection_type'}))
  self.assertEqual(next(f for f in ok['fields'] if f['id']=='c')['mapping'],'collection_type')
 def test_specialized_intake_submission_routes_to_its_own_mncr_sheet(self):
  con=sqlite3.connect(self.db);con.execute('PRAGMA foreign_keys=ON');frm.initialize(con);con.commit()
  schema=json.loads((TEMPLATES/'carbon-intake.json').read_text(encoding='utf-8'))
  saved=frm.save_template(con,{'schema':schema});con.commit()
  values={'collection_fixed':'carbon','received_by':'A','operation':'9','unit_kind':'No determinada',
   'provenance_status':'Contrastada con el registro de campo','box':'C-05','field_number':'10','lab_number':'LAB-10',
   'sample_description':'Carbón de fogón','weight_g':1.1,'radiometry_status':'Sí','radiometry_results':'1200±40 AP',
   'condition_status':'Sin evaluación especializada','entry_checked':True}
  submission=frm.submit(con,{'form':saved['id'],'revision':saved['revision'],'values':values},{});con.commit();con.close()
  out=self.root/'carbon.xlsx';self.request('export',output=str(out))
  from openpyxl import load_workbook
  book=load_workbook(out)
  ws=book['MNCR Anexo 8 - Carbón Vegetal'];self.assertEqual(ws.max_row,2)
  data=dict(zip([c.value for c in ws[1]],[c.value for c in ws[2]]))
  self.assertEqual(data['N°. MC14 (Campo)'],'10');self.assertEqual(data['N°. MC14 (Laboratorio)'],'LAB-10')
  self.assertEqual(data['Radiometría (Sí)'],'X');self.assertIsNone(data['Radiometría (No)'])
  self.assertEqual(data['Peso (gr.)'],1.1);self.assertEqual(data['Resultados'],'1200±40 AP')
  # Un registro de carbón no aparece en la hoja de fragmentarias.
  self.assertEqual(book['MNCR Anexo 3 - Fragmentarias'].max_row,1)
  self.assertEqual(submission['record'],self.request('open')['rows'][0]['registro'])
  book.close()
if __name__=='__main__':unittest.main()
