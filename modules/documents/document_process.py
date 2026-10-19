"""Ejecuta el lector Word separado con límites y retirada de procesos al cancelar."""
from pathlib import Path
import ctypes
import os
import signal
import subprocess
import sys
import tempfile
import time

MAX_OUTPUT = 8 * 1024 * 1024
MAX_ERROR = 64 * 1024
MAX_SECONDS = 30


def runtime_directory():
    configured = os.environ.get("ARCHAEOHUB_DOCUMENT_RUNTIME_DIR")
    if configured:
        return Path(configured).resolve()
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "reading"
    return Path(__file__).resolve().parents[2] / "build/modules/documents/engine/reading"


def legacy_child():
    """Aplica límites antes de sustituir este proceso auxiliar por Antiword en POSIX."""
    import resource
    parent = int(os.environ["ARCHAEOHUB_READER_PARENT_PID"])
    if sys.platform.startswith("linux"):
        libc = ctypes.CDLL(None, use_errno=True)
        if libc.prctl(1, signal.SIGKILL, 0, 0, 0) != 0 or os.getppid() != parent:
            return 1
    resource.setrlimit(resource.RLIMIT_CPU, (15, 15))
    resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_OUTPUT, MAX_OUTPUT))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    if sys.platform.startswith("linux"):
        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
    executable = runtime_directory() / "antiword/antiword"
    os.execv(str(executable), [str(executable), "-m", "UTF-8.txt", "-w", "0", "-"])


class WindowsJob:
    """Limita el lector y lo termina al cerrarse el worker que conserva este handle."""
    def __init__(self, worker=False, child_tree=False):
        self.handle = None
        if os.name != "nt":
            return
        from ctypes import wintypes as wt
        class Basic(ctypes.Structure):
            _fields_ = [("processTime", ctypes.c_longlong), ("jobTime", ctypes.c_longlong),
                        ("flags", wt.DWORD), ("minWorking", ctypes.c_size_t),
                        ("maxWorking", ctypes.c_size_t), ("activeProcesses", wt.DWORD),
                        ("affinity", ctypes.c_size_t), ("priority", wt.DWORD),
                        ("scheduling", wt.DWORD)]
        class IO(ctypes.Structure):
            _fields_ = [(name, ctypes.c_ulonglong) for name in
                        ("readOps", "writeOps", "otherOps", "readBytes", "writeBytes", "otherBytes")]
        class Extended(ctypes.Structure):
            _fields_ = [("basic", Basic), ("io", IO), ("processMemory", ctypes.c_size_t),
                        ("jobMemory", ctypes.c_size_t), ("peakProcess", ctypes.c_size_t),
                        ("peakJob", ctypes.c_size_t)]
        api = ctypes.WinDLL("kernel32", use_last_error=True)
        api.CreateJobObjectW.argtypes = [ctypes.c_void_p, wt.LPCWSTR]
        api.CreateJobObjectW.restype = wt.HANDLE
        api.SetInformationJobObject.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD]
        api.SetInformationJobObject.restype = wt.BOOL
        api.AssignProcessToJobObject.argtypes = [wt.HANDLE, wt.HANDLE]
        api.AssignProcessToJobObject.restype = wt.BOOL
        api.CloseHandle.argtypes = [wt.HANDLE]
        api.CloseHandle.restype = wt.BOOL
        self.api = api
        self.handle = api.CreateJobObjectW(None, None)
        limits = Extended()
        limits.basic.flags = 0x100 if worker else 0x2000 | 0x100 | 0x8 | 0x2
        limits.basic.activeProcesses = 0 if worker else 16 if child_tree else 1
        limits.basic.processTime = 0 if worker else (90 if child_tree else 15) * 10000000
        limits.processMemory = (2048 if worker else 1024 if child_tree else 512) * 1024 * 1024
        if not self.handle or not api.SetInformationJobObject(self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            self.close()
            raise ValueError("No se pudieron aplicar los límites del lector Word. Revisa los permisos del equipo.")

    def assign(self, process):
        if self.handle and not self.api.AssignProcessToJobObject(self.handle, int(process._handle)):
            if process.poll() is None:
                process.kill()
                raise ValueError("No se pudo proteger el proceso del lector Word.")

    def close(self):
        if self.handle:
            self.api.CloseHandle(self.handle)
            self.handle = None


def protect_worker():
    """Acota la memoria del lector separado, sin limitar el proceso principal del Hub."""
    if os.name == "nt":
        from ctypes import wintypes as wt
        job = WindowsJob(worker=True)
        job.api.GetCurrentProcess.argtypes = []
        job.api.GetCurrentProcess.restype = wt.HANDLE
        if not job.api.AssignProcessToJobObject(job.handle, job.api.GetCurrentProcess()):
            job.close()
            raise ValueError("No se pudo aplicar el límite de memoria del lector documental.")
        return job
    if sys.platform.startswith("linux"):
        import resource
        soft, hard = resource.getrlimit(resource.RLIMIT_AS)
        candidates = [2 * 1024 * 1024 * 1024] + [limit for limit in (soft, hard) if limit != resource.RLIM_INFINITY]
        limit = min(candidates)
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    return None


def read_legacy_word(path, cancelled=lambda: False):
    if cancelled():
        raise InterruptedError("Lectura Word cancelada. Se conservó el original.")
    path = Path(path)
    with path.open("rb") as stream:
        if stream.read(8) != bytes.fromhex("d0cf11e0a1b11ae1"):
            raise ValueError("El archivo no es Word binario 97–2003 válido. Si es otro formato, guárdalo como .docx.")
    runtime = runtime_directory()
    executable = runtime / "antiword" / ("antiword.exe" if os.name == "nt" else "antiword")
    mapping = runtime / "antiword/Resources/UTF-8.txt"
    if not executable.is_file() or not mapping.is_file():
        raise ValueError("Falta el lector Word .doc incluido. Repara la instalación o utiliza una copia .docx.")
    environment = os.environ.copy()
    environment.update(ANTIWORDHOME=".", HOME=".", ARCHAEOHUB_READER_PARENT_PID=str(os.getpid()))
    environment.pop("LD_PRELOAD", None)
    if os.name == "nt":
        command = [str(executable), "-m", "UTF-8.txt", "-w", "0", "-"]
    else:
        command = [sys.executable]
        if not getattr(sys, "frozen", False):
            command.append(str(Path(__file__).with_name("document_worker.py")))
        command.append("--legacy-reader")
    job = WindowsJob()
    process = None
    try:
        with tempfile.TemporaryDirectory(prefix="archaeohub-word-") as directory:
            temporary = Path(directory)
            try:
                (temporary / "UTF-8.txt").write_bytes(mapping.read_bytes())
                with path.open("rb") as source, (temporary / "text").open("w+b") as output, (temporary / "error").open("w+b") as errors:
                    process = subprocess.Popen(command, stdin=source, stdout=output, stderr=errors,
                                               cwd=temporary, env=environment,
                                               creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
                    job.assign(process)
                    started = time.monotonic()
                    while process.poll() is None:
                        if cancelled():
                            raise InterruptedError("Lectura Word cancelada. Se conservó el original.")
                        if time.monotonic() - started > MAX_SECONDS:
                            raise ValueError("El lector Word superó 30 segundos. Revisa el documento o conviértelo a .docx.")
                        if os.fstat(output.fileno()).st_size > MAX_OUTPUT or os.fstat(errors.fileno()).st_size > MAX_ERROR:
                            raise ValueError("La salida del lector Word excede el límite permitido.")
                        time.sleep(.05)
                    output.seek(0); errors.seek(0)
                    raw = output.read(MAX_OUTPUT + 1)
                    diagnostic = errors.read(MAX_ERROR + 1)
                    if len(raw) > MAX_OUTPUT or len(diagnostic) > MAX_ERROR:
                        raise ValueError("La salida del lector Word excede el límite permitido.")
                    if process.returncode != 0:
                        if any(word in diagnostic.lower() for word in (b"encrypt", b"password")):
                            raise ValueError("El Word .doc está protegido. Utiliza una copia desbloqueada que puedas leer.")
                        raise ValueError("No se pudo leer el Word binario: está dañado o usa una variante no compatible. Prueba guardarlo como .docx.")
                    return raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
            finally:
                if process is not None and process.poll() is None:
                    process.kill()
                    process.wait(timeout=3)
    finally:
        if process is not None and process.poll() is None:
            process.kill()
            process.wait(timeout=3)
        job.close()
