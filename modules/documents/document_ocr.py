"""OCR local bajo demanda; conserva páginas y confianza del motor como procedencia."""
from pathlib import Path
import math
import time
from document_process import runtime_directory

MAX_OCR_PAGES = 200
MAX_PIXELS = 18000000
MAX_DOCUMENT_SECONDS = 600


def reading_options(value=None):
    if value is None:
        value = {}
    if not isinstance(value, dict):
        raise ValueError("Las opciones de lectura deben ser un objeto.")
    mode = value.get("ocrMode", "off")
    language = value.get("ocrLanguage", "spa+eng")
    if mode not in ("off", "auto", "force") or language not in ("spa", "eng", "spa+eng"):
        raise ValueError("Selecciona un modo OCR y un idioma compatibles.")
    return {"ocrMode": mode, "ocrLanguage": language}


class PdfOcr:
    def __init__(self, path, language, cancelled=lambda: False):
        self.path = Path(path)
        self.language = language
        self.cancelled = cancelled
        self.document = None
        self.engine = None
        self.started = time.monotonic()

    def __enter__(self):
        data = runtime_directory() / "tessdata"
        if not all((data / (language + ".traineddata")).is_file() for language in self.language.split("+")):
            raise ValueError("Faltan los idiomas OCR incluidos. Repara la instalación del lector documental.")
        try:
            import pypdfium2
            import tesserocr
        except ImportError as error:
            raise ValueError("Falta el motor OCR incluido. Repara la instalación o utiliza Sólo texto del PDF.") from error
        try:
            self.document = pypdfium2.PdfDocument(self.path)
            self.engine = tesserocr.PyTessBaseAPI(path=str(data), lang=self.language,
                                               oem=tesserocr.OEM.LSTM_ONLY, psm=tesserocr.PSM.AUTO)
            return self
        except Exception:
            self.__exit__(None, None, None)
            raise

    def page(self, index):
        if self.cancelled():
            raise InterruptedError("OCR cancelado. Se conservó el original.")
        if time.monotonic() - self.started > MAX_DOCUMENT_SECONDS:
            raise ValueError("El OCR del documento superó diez minutos. Divide el PDF; no se truncó su texto.")
        page = self.document[index]
        try:
            width, height = page.get_size()
            if not all(math.isfinite(v) and 0 < v <= 14400 for v in (width, height)):
                raise ValueError("La página PDF tiene dimensiones no admitidas para OCR.")
            scale = min(300 / 72, math.sqrt(MAX_PIXELS / (width * height)))
            bitmap = page.render(scale=scale, draw_annots=False, may_draw_forms=False)
            try:
                with bitmap.to_pil().convert("RGB") as image:
                    if image.width * image.height > MAX_PIXELS + 20000:
                        raise ValueError("La página PDF excede el límite de imagen OCR.")
                    self.engine.SetImage(image)
                    try:
                        if not self.engine.Recognize(timeout=30000):
                            raise ValueError("El OCR de una página superó 30 segundos. Revisa el escaneo.")
                        text = self.engine.GetUTF8Text()
                        confidence = self.engine.MeanTextConf()
                    finally:
                        self.engine.Clear()
            finally:
                bitmap.close()
        finally:
            page.close()
        if self.cancelled():
            raise InterruptedError("OCR cancelado. Se conservó el original.")
        return text, confidence

    def __exit__(self, *_):
        if self.engine is not None:
            self.engine.End()
            self.engine = None
        if self.document is not None:
            self.document.close()
            self.document = None
