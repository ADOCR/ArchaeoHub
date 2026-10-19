"""La preparación de motores no debe sobrescribir entregas enlazadas ni escapar de build."""
from pathlib import Path
import importlib.util
import os
import tempfile
import unittest
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('document_builder',Path(__file__).resolve().parents[1]/'tools/build_document_engine.py')
builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)


class DocumentBuilderTests(unittest.TestCase):
    def test_previous_hardlinked_release_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);build=root/'build';engine=build/'engine';engine.mkdir(parents=True)
            release=root/'release';release.mkdir();(release/'worker').write_bytes(b'old')
            os.link(release/'worker',engine/'worker');staged=build/'new';staged.mkdir();(staged/'worker').write_bytes(b'new')
            previous=builder.install_generation(staged,engine,build)
            self.assertEqual((release/'worker').read_bytes(),b'old');self.assertEqual((previous/'worker').read_bytes(),b'old');self.assertEqual((engine/'worker').read_bytes(),b'new')
    def test_failed_swap_restores_previous_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            build=Path(directory)/'build';engine=build/'engine';engine.mkdir(parents=True);(engine/'worker').write_text('old')
            with self.assertRaises(FileNotFoundError):builder.install_generation(build/'missing',engine,build)
            self.assertEqual((engine/'worker').read_text(),'old')
    def test_destination_outside_build_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);build=root/'build';build.mkdir()
            with self.assertRaises(ValueError):builder.install_generation(build/'new',root/'other',build)

if __name__=='__main__':unittest.main()
