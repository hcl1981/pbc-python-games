#!/usr/bin/env python3
"""Testhilfe: Dateien in das Flash-Abbild des PBC+-Emulators legen und Programme mit
Tastenskript laufen lassen.

  emu.py put  FLASH datei [datei ...]     legt Dateien ins Dateisystem (Abbild wird bei Bedarf angelegt)
  emu.py run  FLASH skript.pcs [sek]      startet das Abbild (main.py läuft an) mit Tasten-/Foto-Skript
  emu.py exec FLASH 'python-code' [sek]   führt Code an der REPL aus und zeigt die Ausgabe

Skriptbefehle (run): wait MS | keydown X | keyup X | screenshot DATEI.png | quit
Tasten: up down left right, a = Mitte, s = A, d = B   (keydown/keyup nehmen EIN Zeichen:
  für die Richtungen stattdessen 'key up' usw. = kurzer Druck von 60 ms)
"""
import os, subprocess, sys, time, select
HERE = os.path.dirname(os.path.abspath(__file__))
EMU = os.environ.get('PBC_EMU', 'pbconpc')                     # PBConPC, mit pbconpc_keydown.patch gebaut
UF2 = os.environ.get('PBC_UF2', 'micropython-PBC_PLUS.uf2')   # Firmware für ein neues Abbild


def start(flash, extra=()):
    args = [EMU, '--headless', '--flash', flash] + list(extra)
    if not os.path.exists(flash):
        args.append(UF2)
    return args


class Repl:
    def __init__(self, flash, timeout=120):
        self.p = subprocess.Popen(start(flash, ['--usb-console', '--timeout', str(timeout)]),
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.buf = b''
        time.sleep(3)                    # hochfahren; ein laufendes main.py wird gleich abgebrochen
        for _ in range(20):
            self.p.stdin.write(b'\r\x03\x03'); self.p.stdin.flush()
            try:
                self.until(b'>>> ', 1.5)
                break
            except RuntimeError as e:
                if 'beendet' in str(e):
                    raise
        else:
            raise RuntimeError('keine REPL')
        time.sleep(0.3)
        self.buf = b''
        self.p.stdin.write(b'\x01'); self.p.stdin.flush()
        self.until(b'CTRL-B to exit', 10); self.until(b'>', 5)

    def until(self, token, t):
        end = time.time() + t
        while token not in self.buf:
            if time.time() > end:
                raise RuntimeError('Zeit um, warte auf %r, habe %r' % (token, self.buf[-300:]))
            if select.select([self.p.stdout], [], [], 0.2)[0]:
                d = os.read(self.p.stdout.fileno(), 65536)
                if not d:
                    raise RuntimeError('Emulator beendet: %r' % self.buf[-300:])
                self.buf += d
        i = self.buf.index(token) + len(token)
        out, self.buf = self.buf[:i], self.buf[i:]
        return out

    def run(self, code, t=30):
        self.p.stdin.write(code.encode() + b'\x04'); self.p.stdin.flush()
        self.until(b'OK', 10)
        out = self.until(b'\x04', t)[:-1]
        err = self.until(b'\x04>', t)[:-2]
        if err:
            raise RuntimeError(err.decode(errors='replace'))
        return out.decode(errors='replace')

    def put(self, path, name=None):
        name = name or os.path.basename(path)
        data = open(path, 'rb').read()
        self.run("f=open(%r,'wb')" % name)
        for i in range(0, len(data), 512):
            self.run("f.write(bytes.fromhex('%s'))" % data[i:i + 512].hex())
        self.run('f.close()')
        print('  ', name, len(data), 'Bytes')

    def close(self):
        try:
            self.p.stdin.close()
        except Exception:
            pass
        try:
            self.p.wait(8)               # Ende der Eingabe beendet den Emulator; erst dann steht das Abbild
        except subprocess.TimeoutExpired:
            import signal
            self.p.send_signal(signal.SIGINT)
            try:
                self.p.wait(5)
            except subprocess.TimeoutExpired:
                self.p.kill(); self.p.wait()
                print('WARNUNG: Emulator musste abgebrochen werden, Abbild evtl. nicht gespeichert')


if __name__ == '__main__':
    cmd, flash = sys.argv[1], sys.argv[2]
    if cmd == 'put':
        r = Repl(flash)
        for f in sys.argv[3:]:
            if '=' in f:
                src, name = f.split('=', 1)
                r.put(src, name)
            else:
                r.put(f)
        r.close()
    elif cmd == 'exec':
        r = Repl(flash)
        try:
            print(r.run(sys.argv[3], float(sys.argv[4]) if len(sys.argv) > 4 else 30))
        finally:
            r.close()
    elif cmd == 'run':
        t = sys.argv[4] if len(sys.argv) > 4 else '120'
        sys.exit(subprocess.call(start(flash, ['--script', sys.argv[3], '--timeout', t])))
