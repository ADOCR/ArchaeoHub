"""Contratos de lectura, procedencia y cancelación sin descargar modelos OCR."""
from pathlib import Path
from unittest.mock import patch
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pypdf import PdfWriter

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"modules/documents"))
from document_worker import extract
from document_ocr import reading_options
from document_process import read_legacy_word
from document_library import analyze, export
from document_worker_tests import create_pdf


class FakeOcr:
    calls=[]
    def __init__(self,*_):pass
    def __enter__(self):return self
    def __exit__(self,*_):pass
    def page(self,index):
        self.calls.append(index)
        return f"Texto reconocido de prueba: página {index+1}, 17 fragmentos cerámicos.",60


class DocumentReadingContracts(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.environment=patch.dict(os.environ,{"ARCHAEOHUB_DOCUMENT_RUNTIME_DIR":str(self.root/"missing-runtime")})
        self.environment.start()
        FakeOcr.calls=[]

    def tearDown(self):
        self.environment.stop()
        self.temp.cleanup()

    def scan(self,pages=1):
        path=self.root/"Escaneo.pdf"
        writer=PdfWriter()
        for _ in range(pages):writer.add_blank_page(width=600,height=800)
        writer.write(path);writer.close()
        return path

    def test_options_reject_unknown_modes_and_languages(self):
        for value in ([],{"ocrMode":"execute"},{"ocrLanguage":"../../eng"}):
            with self.assertRaises(ValueError):reading_options(value)
        self.assertEqual(reading_options()["ocrMode"],"off")

    def test_digital_pdf_does_not_require_ocr_even_in_auto_mode(self):
        path=self.root/"Digital.pdf";create_pdf(path)
        with patch("document_ocr.PdfOcr",side_effect=AssertionError("No debe cargar OCR")):
            result=extract(path,options={"ocrMode":"auto"})
        self.assertEqual(result["ocrPages"],[])
        self.assertEqual(result["blocks"][0]["method"],"pdf-text")

    def test_missing_ocr_explains_repair_and_keeps_original(self):
        path=self.scan();before=path.read_bytes()
        with self.assertRaisesRegex(ValueError,"idiomas OCR"):
            extract(path,options={"ocrMode":"auto"})
        self.assertEqual(path.read_bytes(),before)

    def test_force_ocr_replaces_text_without_duplicate_blocks(self):
        path=self.root/"Digital.pdf";create_pdf(path)
        before=hashlib.sha256(path.read_bytes()).digest()
        with patch("document_ocr.PdfOcr",FakeOcr):
            result=extract(path,options={"ocrMode":"force"})
        self.assertEqual(FakeOcr.calls,[0]);self.assertEqual(len(result["blocks"]),1)
        self.assertEqual(result["blocks"][0]["locator"],"p. 1 · OCR")
        self.assertEqual(result["blocks"][0]["confidence"],60)
        self.assertTrue(any("baja confianza" in warning for warning in result["warnings"]))
        self.assertEqual(hashlib.sha256(path.read_bytes()).digest(),before)

    def test_ocr_page_budget_is_checked_before_loading_native_engine(self):
        path=self.scan(201)
        with patch("document_ocr.PdfOcr",side_effect=AssertionError("No debe cargar OCR")):
            with self.assertRaisesRegex(ValueError,"200 páginas OCR"):
                extract(path,options={"ocrMode":"auto"})

    def test_pdf_cancellation_does_not_publish_a_plan(self):
        path=self.scan();flag=self.root/"cancel";flag.touch()
        plan=self.root/"plan.json"
        with self.assertRaises(InterruptedError):
            analyze({"paths":[str(path)],"planFile":str(plan),"cancelFile":str(flag),"reading":{"ocrMode":"auto"}})
        self.assertFalse(plan.exists())

    def test_cancelled_word_never_starts_an_external_reader(self):
        with patch("document_process.subprocess.Popen") as process:
            with self.assertRaises(InterruptedError):read_legacy_word(self.root/"Word.doc",lambda:True)
        process.assert_not_called()

    def test_fake_legacy_word_is_rejected_before_execution(self):
        path=self.root/"Falso.doc";path.write_bytes(b"This is not an OLE Word file")
        with patch("document_process.subprocess.Popen") as process:
            with self.assertRaisesRegex(ValueError,"Word binario"):read_legacy_word(path)
        process.assert_not_called()

    def test_export_retains_ocr_provenance_and_original_hash(self):
        path=self.scan();destination=self.root/"Salida";destination.mkdir();plan=self.root/"plan.json"
        with patch("document_ocr.PdfOcr",FakeOcr):
            result=analyze({"paths":[str(path)],"planFile":str(plan),"reading":{"ocrMode":"auto"}})
        output=export({"planFile":str(plan),"planDigest":result["planDigest"],"destination":str(destination)})
        note=next((Path(output["folder"])/"Documentos").glob("*.md")).read_text(encoding="utf-8")
        self.assertIn("Reconocido por OCR",note);self.assertIn("60/100",note)
        self.assertIn(hashlib.sha256(path.read_bytes()).hexdigest(),note)
        document=json.loads(plan.read_text(encoding="utf-8"))["items"][0]
        self.assertEqual(document["ocrPages"],[1])

    def test_worker_preserves_single_reply_protocol_and_supports_opt_in_progress(self):
        path=self.root/"Notas.md";path.write_text("# Prueba\n17 fragmentos cerámicos.",encoding="utf-8")
        worker=Path(__file__).resolve().parents[1]/"modules/documents/document_worker.py"
        for enabled in (False,True):
            request={"schemaVersion":1,"paths":[str(path)],"reportProgress":enabled}
            run=subprocess.run([sys.executable,str(worker)],input=json.dumps(request).encode(),capture_output=True,timeout=30)
            replies=[json.loads(line) for line in run.stdout.splitlines()]
            self.assertEqual(run.returncode,0,(run.stderr,replies))
            self.assertTrue(replies[-1]["ok"])
            self.assertEqual(len(replies),2 if enabled else 1)
            if enabled:self.assertEqual(replies[0]["type"],"progress")

    def test_ocr_text_cannot_create_remote_images_or_unverified_wiki_links(self):
        path=self.scan();destination=self.root/"Salida";destination.mkdir();plan=self.root/"plan.json"
        with patch("document_ocr.PdfOcr",FakeOcr),patch.object(FakeOcr,"page",return_value=("![remote](https://example.invalid/image) [[Inventada]] <script>test</script>",90)):
            result=analyze({"paths":[str(path)],"planFile":str(plan),"reading":{"ocrMode":"auto"}})
        output=export({"planFile":str(plan),"planDigest":result["planDigest"],"destination":str(destination),"automaticLinks":False})
        note=next((Path(output["folder"])/"Documentos").glob("*.md")).read_text(encoding="utf-8")
        self.assertNotIn("![remote]",note);self.assertNotIn("[[Inventada]]",note);self.assertNotIn("<script>",note)


if __name__=="__main__":unittest.main()
