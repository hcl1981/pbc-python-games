#!/usr/bin/env python3
"""Kopiert die Spiele über USB auf einen PBC+ mit MicroPython (ohne mpremote).

    python3 werkzeuge/aufspielen.py [/dev/ttyACM0] [datei ...]

Ohne Dateien: alle *.py, *.png und *.bin der obersten Ebene. Ein laufendes Programm
wird angehalten; fehlt main.py auf dem Gerät, wird das Startmenü angelegt.
Am Ende startet das Gerät neu. Nur Linux (termios).
"""
import glob, os, select, sys, termios, time

HERE = os.path.dirname(os.path.abspath(__file__))


class Geraet:
    def __init__(self, port):
        self.fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        a = termios.tcgetattr(self.fd)
        a[0] = a[1] = a[3] = 0
        a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
        termios.tcsetattr(self.fd, termios.TCSANOW, a)
        self.buf = b''
        for _ in range(10):                      # anhalten, bis die REPL antwortet
            os.write(self.fd, b'\r\x03\x03')
            try:
                self.bis(b'>>> ', 1.0)
                break
            except TimeoutError:
                pass
        else:
            raise SystemExit('Der PBC+ antwortet nicht (läuft MicroPython?)')
        time.sleep(0.2)
        self.lesen(0.2)
        self.buf = b''
        os.write(self.fd, b'\x01')
        self.bis(b'CTRL-B to exit', 5)
        self.bis(b'>', 2)

    def lesen(self, t):
        if select.select([self.fd], [], [], t)[0]:
            self.buf += os.read(self.fd, 65536)

    def bis(self, marke, t):
        ende = time.time() + t
        while marke not in self.buf:
            if time.time() > ende:
                raise TimeoutError(repr(self.buf[-200:]))
            self.lesen(0.1)
        i = self.buf.index(marke) + len(marke)
        aus, self.buf = self.buf[:i], self.buf[i:]
        return aus

    def lauf(self, code, t=20):
        daten = code.encode() + b'\x04'
        for i in range(0, len(daten), 256):      # nicht schneller, als das Gerät liest
            os.write(self.fd, daten[i:i + 256])
            time.sleep(0.003)
        self.bis(b'OK', 5)
        aus = self.bis(b'\x04', t)[:-1]
        fehler = self.bis(b'\x04>', t)[:-2]
        if fehler:
            raise SystemExit(fehler.decode(errors='replace'))
        return aus.decode(errors='replace')

    def datei(self, pfad, name=None):
        name = name or os.path.basename(pfad)
        daten = open(pfad, 'rb').read()
        self.lauf("f=open(%r,'wb')" % name)
        for i in range(0, len(daten), 384):
            self.lauf("f.write(bytes.fromhex('%s'))" % daten[i:i + 384].hex())
        self.lauf('f.close()')
        groesse = int(self.lauf("import os\nprint(os.stat(%r)[6])" % name))
        if groesse != len(daten):
            raise SystemExit('%s: %d statt %d Bytes angekommen' % (name, groesse, len(daten)))
        print('  %-24s %6d Bytes' % (name, len(daten)))


if __name__ == '__main__':
    arg = sys.argv[1:]
    port = arg.pop(0) if arg and arg[0].startswith('/dev/') else '/dev/ttyACM0'
    dateien = arg or sorted(sum((glob.glob(os.path.join(HERE, '..', m)) for m in ('*.py', '*.png', '*.bin')), []))
    g = Geraet(port)
    for f in dateien:
        g.datei(f)
    if 'False' in g.lauf("import os\nprint('main.py' in os.listdir('/'))"):
        g.lauf("f=open('main.py','w')\nf.write('import pbc\\npbc.menu()\\n')\nf.close()")
        print('  main.py (Startmenü) angelegt')
    frei = g.lauf("import os\ns=os.statvfs('/')\nprint(s[0]*s[3]//1024)").strip()
    print(len(dateien), 'Dateien kopiert, frei:', frei, 'KB')
    os.write(g.fd, b'\x02')                      # raus aus der Roh-REPL
    time.sleep(0.2)
    os.write(g.fd, b'\x04')                      # Soft-Reset: main.py startet
