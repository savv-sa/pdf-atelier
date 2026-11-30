"""Lancement de PDF Atelier (utilisé aussi par PyInstaller)."""
import sys

from pdfatelier.app import run

if __name__ == "__main__":
    sys.exit(run())
