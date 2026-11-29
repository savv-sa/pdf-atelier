"""Lancement de PDF Atelier (utilisé aussi par PyInstaller)."""
import sys

from pdfatelier.app import main

if __name__ == "__main__":
    sys.exit(main())
