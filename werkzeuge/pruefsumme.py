"""Prüfsumme über das Dateisystem eines PBC+ mit MicroPython.

Der Code läuft auf dem Gerät und gibt Board-Name, Modul pbc, die Marke aus werk.txt und eine
Prüfsumme über alle Dateien aus (Namen, Größen, Inhalte; ohne werk.txt). werksabbild.py
schreibt sie beim Bauen in die Marke. PBC+ Autoflash (Repo pbc-autoflash) enthält denselben
Code und erkennt daran, ob ein Gerät noch im Auslieferungszustand ist. Beide müssen gleich
bleiben.
"""
GERAETECODE = """
import sys, os
try:
    import pbc
    _p = 'ja'
except Exception:
    _p = 'nein'
def _summe():
    import hashlib, binascii
    h = hashlib.sha256()
    for n in sorted(os.listdir()):
        if n == 'werk.txt':
            continue
        st = os.stat(n)
        if st[0] & 0x4000:
            h.update(('%s/' % n).encode())
            continue
        h.update(('%s:%d:' % (n, st[6])).encode())
        with open(n, 'rb') as f:
            while True:
                b = f.read(1024)
                if not b:
                    break
                h.update(b)
    return binascii.hexlify(h.digest()).decode()[:16]
try:
    _w = open('werk.txt').read().strip()
except Exception:
    _w = ''
try:
    _s = _summe()
except Exception:
    _s = '?'
print('<<' + sys.implementation._machine + '|' + _p + '|' + _w + '|' + _s + '>>')
"""
