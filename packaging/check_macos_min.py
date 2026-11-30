"""Vérifie que tous les binaires de l'application fonctionnent sur la version
minimale de macOS annoncée (sinon l'application s'arrêterait au démarrage
sur les Mac plus anciens). Utilisation : python packaging/check_macos_min.py "dist/PDF Atelier.app" 11.0"""
import re
import subprocess
import sys
from pathlib import Path


def version_tuple(v: str):
    return tuple(int(x) for x in v.split("."))


def min_versions(path: Path):
    out = subprocess.run(["otool", "-l", str(path)], capture_output=True, text=True).stdout
    found = re.findall(r"cmd LC_BUILD_VERSION.*?minos ([\d.]+)", out, re.S)
    found += re.findall(r"cmd LC_VERSION_MIN_MACOSX.*?version ([\d.]+)", out, re.S)
    return found


def main():
    app, target = Path(sys.argv[1]), version_tuple(sys.argv[2])
    bad = []
    checked = 0
    for f in app.rglob("*"):
        if not f.is_file() or f.is_symlink():
            continue
        with open(f, "rb") as fh:
            magic = fh.read(4)
        if magic not in (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\xce\xfa\xed\xfe"):
            continue
        checked += 1
        for v in min_versions(f):
            if version_tuple(v) > target:
                bad.append((v, f.relative_to(app)))
    print(f"{checked} binaires vérifiés")
    for v, f in sorted(set(bad)):
        print(f"  ✗ exige macOS {v} : {f}")
    if bad:
        sys.exit(f"ÉCHEC : {len(bad)} binaire(s) exigent un macOS plus récent que {sys.argv[2]}")
    print(f"OK : tout fonctionne dès macOS {sys.argv[2]}")


if __name__ == "__main__":
    main()
