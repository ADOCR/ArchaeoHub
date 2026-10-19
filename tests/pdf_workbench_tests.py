"""Contratos PDF con originales sintéticos y un recorrido completo de consentimiento local."""
from pathlib import Path
from datetime import datetime,timezone,timedelta
from io import BytesIO
import hashlib
import json
import os
import re
import sqlite3
import sys
import tempfile
import unittest
import zipfile
from contextlib import closing
import importlib.util
HAS_PDFIUM=importlib.util.find_spec("pypdfium2") is not None
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'modules/documents'))
from pypdf import PdfReader,PdfWriter
from pdf_store import Store,sha,restore,safe_name
from pdf_transform import overlay,page_selection,rectangle,preflight
from pdf_workbench import dispatch
from pdf_signatures import CONSENT_TEXT


class PdfTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.store=self.root/'store'
        self.a=self.make('a.pdf',['ALFA SECRETO 123','BETA PUBLICO'])
        self.b=self.make('b.pdf',['GAMMA TERCERO'])
        self.hashes={p:sha(p) for p in (self.a,self.b)}
    def tearDown(self):
        for path,digest in self.hashes.items():self.assertEqual(sha(path),digest)
        self.temp.cleanup()
    def make(self,name,texts):
        writer=PdfWriter()
        for text in texts:
            page=writer.add_blank_page(400,500);overlay(page,text,[.1,.1,.8,.1])
        path=self.root/name
        with path.open('wb') as stream:writer.write(stream)
        return path
    def call(self,action,**values):return dispatch({'schemaVersion':1,'op':'pdf.'+action,'store':str(self.store),**values})
    def imported(self,path=None):return self.call('import',paths=[str(path or self.a)])['outputs'][0]
    def path(self,row):return self.store/row['relative']
    def transformed(self,row,action,**options):return self.call('transform',documents=[row['id']],warningsAccepted=True,options={'action':action,**options})['outputs']
    def test_merge_split_reorder_rotate_compress_preserve_originals(self):
        a=self.imported();b=self.imported(self.b)
        merge=self.call('transform',documents=[a['id'],b['id']],warningsAccepted=True,options={'action':'merge'})['outputs'][0]
        self.assertEqual(len(PdfReader(self.path(merge)).pages),3)
        reorder=self.transformed(a,'reorder',pages='2,1')[0]
        self.assertIn('BETA',PdfReader(self.path(reorder)).pages[0].extract_text())
        self.assertEqual(len(self.transformed(a,'split',pages='2,1',separate=True)),2)
        rotated=self.transformed(a,'rotate',pages='1',angle=90)[0]
        self.assertEqual(PdfReader(self.path(rotated)).pages[0].rotation,90)
        compressed=self.transformed(a,'compress')[0]
        self.assertIn('SECRETO',PdfReader(self.path(compressed)).pages[0].extract_text())
        second=self.transformed(a,'compress')[0]
        self.assertNotEqual(compressed['relative'],second['relative'])
    def test_watermark_and_annotation(self):
        a=self.imported();water=self.transformed(a,'watermark',text='COPIA LOCAL')[0]
        self.assertIn('COPIA LOCAL',PdfReader(self.path(water)).pages[0].extract_text())
        note=self.transformed(a,'annotate',text='Revisar procedencia')[0]
        annotation=PdfReader(self.path(note)).pages[0]['/Annots'][0].get_object()
        self.assertEqual(annotation['/Contents'],'Revisar procedencia')
        self.assertIn('Revisar procedencia'.encode().hex().encode(),annotation['/AP']['/N'].get_object().get_data())
        if HAS_PDFIUM:
            import pypdfium2
            pdf=pypdfium2.PdfDocument(self.path(note));page=pdf[0];bitmap=page.render(scale=2,draw_annots=True)
            try:
                image=bitmap.to_pil().convert('RGB')
                pixels=[image.getpixel((x,y)) for y in range(105,175) for x in range(85,700)]
                self.assertGreater(sum(max(color)<80 for color in pixels),30)
                image.close()
            finally:bitmap.close();page.close();pdf.close()
    @unittest.skipUnless(HAS_PDFIUM,"PDFium opcional requerido para renderizar")
    def test_redaction_removes_original_objects_and_pixels(self):
        a=self.imported()
        redacted=self.transformed(a,'redact',regions=[{'page':1,'rect':[0,0,1,.4]}])[0]
        path=self.path(redacted);reader=PdfReader(path)
        self.assertNotIn('SECRETO',''.join(p.extract_text() for p in reader.pages))
        self.assertNotIn(b'SECRETO',path.read_bytes())
        self.assertNotIn('/Annots',reader.pages[0])
        import pypdfium2
        pdf=pypdfium2.PdfDocument(path);page=pdf[0];bitmap=page.render(scale=1)
        try:
            image=bitmap.to_pil().convert('RGB')
            self.assertLess(max(image.getpixel((200,50))),5)
            self.assertGreater(min(image.getpixel((200,450))),245)
            image.close()
        finally:bitmap.close();page.close();pdf.close()
    @unittest.skipUnless(HAS_PDFIUM,"PDFium opcional requerido para renderizar")
    def test_preview_generates_local_image(self):
        a=self.imported();result=self.call('preview',document=a['id'],page=1)
        self.assertTrue(Path(result['preview']).is_file());self.assertEqual(result['inspection']['pageCount'],2)
        self.assertEqual(Path(result['documentPath']),self.path(a));self.assertEqual(result['document']['id'],a['id'])
    def test_locate_verifies_hash_expiry_and_managed_state(self):
        a=self.imported();result=self.call('locate',document=a['id'])
        self.assertEqual(Path(result['documentPath']),self.path(a));self.assertEqual(result['document']['id'],a['id'])
        with self.assertRaises(ValueError):self.call('locate',document='../a.pdf')
        path=self.path(a);path.chmod(0o600);path.write_bytes(b'changed')
        with self.assertRaises(ValueError):self.call('locate',document=a['id'])
        b=self.imported(self.b)
        with closing(sqlite3.connect(self.store/'catalog.sqlite',isolation_level=None)) as db:db.execute("UPDATE documents SET expires='2000-01-01T00:00:00+00:00' WHERE id=?",(b['id'],))
        with self.assertRaises(ValueError):self.call('locate',document=b['id'])
        self.call('delete',document=b['id'],confirmation='DELETE')
        with self.assertRaises(ValueError):self.call('locate',document=b['id'])
    def test_long_names_keep_extension_and_legacy_pdf_opens_without_mutation(self):
        long=self.make('documento-'+('largo-'*18)+'.pdf',['PDF LARGO'])
        row=self.imported(long);self.assertTrue(row['name'].endswith('.pdf'));self.assertLessEqual(len(row['name']),100)
        output=self.transformed(row,'rotate',angle=90)[0];self.assertTrue(output['name'].endswith('.pdf'))
        old=self.path(output);legacy=old.with_suffix('');old.rename(legacy)
        with closing(sqlite3.connect(self.store/'catalog.sqlite',isolation_level=None)) as db:
            db.execute('UPDATE documents SET name=?,relative=? WHERE id=?',('nombre-antiguo-sin-extension',legacy.relative_to(self.store).as_posix(),output['id']))
        found=next(r for r in self.call('status')['documents'] if r['id']==output['id']);self.assertTrue(found['isPdf'])
        result=self.call('locate',document=output['id'],openPdf=True)
        self.assertEqual(Path(result['documentPath']),legacy);self.assertTrue(result['viewerPath'].endswith('.pdf'));self.assertEqual(sha(result['viewerPath']),output['sha256'])
        exported=self.call('export',document=output['id'],destination=str(self.root))['file'];self.assertTrue(exported.endswith('.pdf'));self.assertEqual(sha(exported),output['sha256']);self.assertTrue(legacy.is_file())
        self.assertEqual(len(self.call('status')['documents']),2)
    def test_unsafe_inputs_and_incomplete_reordering_rejected(self):
        for selection in ('0','3','1,1','2-1','1;rm','1-99999'):
            with self.assertRaises(ValueError):page_selection(selection,2)
        with self.assertRaises(ValueError):rectangle([0,0,float('nan'),1])
        a=self.imported()
        with self.assertRaises(ValueError):self.transformed(a,'reorder',pages='1')
        with self.assertRaises(ValueError):self.call('transform',documents=[a['id']],options={'action':'compress'})
        with self.assertRaises(ValueError):self.transformed(a,'redact',regions=[{'page':100,'rect':[0,0,.5,.5]}])
    def test_encrypted_pdf_rejected_without_publishing(self):
        writer=PdfWriter();writer.add_blank_page(100,100);writer.encrypt('clave')
        path=self.root/'encrypted.pdf'
        with path.open('wb') as stream:writer.write(stream)
        with self.assertRaises(ValueError):self.imported(path)
        self.assertEqual(self.call('status')['documents'],[])
        self.assertEqual(list((self.store/'originals').iterdir()),[])
    def test_changed_managed_file_detected(self):
        a=self.imported();path=self.path(a);path.chmod(0o600);path.write_bytes(b'changed')
        with self.assertRaises(ValueError):self.call('inspect',document=a['id'])
    def test_log_rejects_update_and_detects_tampering(self):
        self.imported()
        with closing(sqlite3.connect(self.store/'catalog.sqlite',isolation_level=None)) as db:
            with self.assertRaises(sqlite3.IntegrityError):db.execute("UPDATE events SET action='changed'")
            with self.assertRaises(sqlite3.IntegrityError):db.execute('DELETE FROM events')
            db.execute('DROP TRIGGER events_no_update');db.execute("UPDATE events SET payload='{}'")
        with self.assertRaises(ValueError):self.call('history')
    def test_backup_restore_and_deletion_keep_external_original(self):
        a=self.imported();backup=self.call('backup',destination=str(self.root))['file']
        target=self.root/'restored';restore(backup,target)
        with Store(target) as store:self.assertTrue(store.verify_log()['events']);self.assertEqual(sha(store.path(store.get(a['id']))),a['sha256'])
        with self.assertRaises(ValueError):self.call('delete',document=a['id'])
        self.call('delete',document=a['id'],confirmation='DELETE');self.assertFalse(self.path(a).exists());self.assertTrue(self.a.exists())
    def test_backup_zip_traversal_rejected(self):
        path=self.root/'evil.zip'
        with zipfile.ZipFile(path,'w') as archive:
            archive.writestr('../outside','secret');archive.writestr('backup-manifest.json','{}')
        with self.assertRaises(ValueError):restore(path,self.root/'bad')
        self.assertFalse((self.root/'outside').exists())
    def test_expiry_blocks_export_and_previews(self):
        a=self.imported()
        with closing(sqlite3.connect(self.store/'catalog.sqlite',isolation_level=None)) as db:db.execute("UPDATE documents SET expires='2000-01-01T00:00:00+00:00'")
        with self.assertRaises(ValueError):self.call('export',document=a['id'],destination=str(self.root))
        with self.assertRaises(ValueError):self.call('preview',document=a['id'])
        self.call('delete',document=a['id'],confirmation='DELETE')
    def test_unavailable_office_conversion_is_recoverable(self):
        path=self.root/'word.docx';path.write_bytes(b'office fixture')
        row=self.imported(path)
        with self.assertRaisesRegex(ValueError,'LibreOffice'):self.call('office',document=row['id'],warningsAccepted=True,options={'executable':str(self.root/'missing')})
        self.assertEqual(self.call('status')['documents'][0]['id'],row['id'])
    @unittest.skipUnless(HAS_PDFIUM,"PDFium opcional requerido para renderizar")
    def test_end_to_end_import_transform_invite_consent_seal_export_backup(self):
        row=self.imported();row=self.transformed(row,'watermark',text='BORRADOR')[0]
        result=self.call('invite',document=row['id'],options={'acknowledged':True,'fields':[{'page':1,'rect':[.1,.7,.7,.1],'signer':'Persona de prueba'}]})
        with zipfile.ZipFile(self.path(result['output'])) as packet:
            text=packet.read('firmante-1.html').decode()
            payload=json.loads(re.search(r'const request=(.*?);const name=',text).group(1))
            self.assertNotIn('https://',text)
        response={**payload,'name':'Persona de prueba','consent':True,'consentText':CONSENT_TEXT,'clientAt':'2026-10-18T12:00:00Z'}
        path=self.root/'response.json';path.write_text(json.dumps(response),encoding='utf-8')
        invalid={**response,'consentText':'Otro consentimiento diferente al que se solicitó.'};path.write_text(json.dumps(invalid),encoding='utf-8')
        with self.assertRaises(ValueError):self.call('consent',response=str(path))
        path.write_text(json.dumps(response),encoding='utf-8')
        self.call('consent',response=str(path))
        with self.assertRaises(ValueError):self.call('consent',response=str(path))
        sealed=self.call('seal',session=result['session'])['outputs']
        final=sealed[0];receipt=json.loads(self.path(sealed[1]).read_text())
        self.assertEqual(receipt['finalSha256'],sha(self.path(final)))
        self.assertFalse(receipt['qualifiedSignature']);self.assertFalse(receipt['identityVerified'])
        exported=self.call('export',document=final['id'],destination=str(self.root))['file']
        self.assertEqual(sha(exported),final['sha256'])
        with self.assertRaises(ValueError):self.call('seal',session=result['session'])
        self.assertTrue(Path(self.call('backup',destination=str(self.root))['file']).is_file())
        events=self.call('history')['events'];self.assertIn('signature.sealed',[r['action'] for r in events])
    @unittest.skipUnless(HAS_PDFIUM,"PDFium opcional requerido para renderizar")
    def test_forged_consent_and_missing_signers_rejected(self):
        row=self.imported();result=self.call('invite',document=row['id'],options={'acknowledged':True,'fields':[{'page':1,'rect':[.1,.7,.7,.1],'signer':'Una persona'}]})
        path=self.root/'forged.json';path.write_text(json.dumps({'session':result['session'],'signer':'Una persona','token':'inventado','consent':True}))
        with self.assertRaises(ValueError):self.call('consent',response=str(path))
        with self.assertRaises(ValueError):self.call('seal',session=result['session'])
    def test_cancellation_rolls_back_without_half_outputs(self):
        flag=self.root/'cancel';flag.write_text('cancel')
        with self.assertRaises(InterruptedError):self.call('import',paths=[str(self.a)],cancelFile=str(flag))
        self.assertEqual(self.call('status')['documents'],[])
    def test_export_is_exclusive_and_does_not_share_source_bytes(self):
        row=self.imported();exported=Path(self.call('export',document=row['id'],destination=str(self.root))['file'])
        before=exported.read_bytes()
        with self.assertRaises(FileExistsError):self.call('export',document=row['id'],destination=str(self.root))
        self.assertEqual(exported.read_bytes(),before)
        exported.write_bytes(b'edited copy')
        self.assertEqual(sha(self.path(row)),row['sha256'])
        self.assertFalse(list(self.root.glob('.archaeohub-export-*')))
    def test_overlay_uses_visible_crop_and_rejects_silent_name_substitution(self):
        from pypdf.generic import RectangleObject
        writer=PdfWriter();page=writer.add_blank_page(600,800);page.cropbox=RectangleObject([100,200,500,700]);overlay(page,'NOMBRE',[.1,.1,.5,.1])
        self.assertIn(b'140.000 602.000 Tm',page.get_contents().get_data())
        with self.assertRaisesRegex(ValueError,'latinas'):overlay(page,'NOMBRE \u4e2d',[.1,.1,.5,.1])
    def test_backup_progress_and_cancellation_publish_no_partial_zip(self):
        self.imported();updates=[]
        with Store(self.store) as store:
            with self.assertRaises(InterruptedError):store.backup(self.root,lambda **value:updates.append(value),lambda:True)
        self.assertFalse(list(self.root.glob('ArchaeoHub-PDF-*.zip')))
        self.assertFalse(list(self.root.glob('.archaeohub-backup-*')))
        with Store(self.store) as store:store.backup(self.root,lambda **value:updates.append(value))
        self.assertGreater(len(updates),1);self.assertTrue(all(0<=value['progress']<=1 for value in updates))
    def test_restore_rejects_case_collisions(self):
        path=self.root/'collision.zip'
        with zipfile.ZipFile(path,'w') as archive:
            archive.writestr('a','a');archive.writestr('A','b');archive.writestr('backup-manifest.json','{}')
        with self.assertRaises(ValueError):restore(path,self.root/'collision')
    def test_safe_names(self):
        self.assertEqual(safe_name('CON'),'documento');self.assertNotIn('/',safe_name('../../photo.pdf'))

    @unittest.skipUnless(HAS_PDFIUM and bool(os.environ.get('ARCHAEOHUB_DOCUMENT_RUNTIME_DIR')), 'OCR requiere runtime de lectura preparado')
    def test_real_ocr_produces_searchable_text_without_original_changes(self):
        from PIL import Image,ImageDraw,ImageFont
        image=Image.new('RGB',(1400,500),'white');draw=ImageDraw.Draw(image)
        font=ImageFont.truetype('arial.ttf' if os.name=='nt' else 'DejaVuSans.ttf',52)
        draw.text((70,100),'INVENTARIO DE PRUEBA',fill='black',font=font)
        draw.text((70,210),'17 fragmentos ceramicos',fill='black',font=font)
        source=self.root/'scan.pdf';image.save(source,format='PDF');image.close()
        original=sha(source);row=self.imported(source);output=self.transformed(row,'ocr',language='spa+eng')[0]
        text=PdfReader(self.path(output)).pages[0].extract_text()
        self.assertIn('INVENTARIO',text);self.assertIn('fragmentos',text);self.assertEqual(sha(source),original)

if __name__=='__main__':unittest.main()
