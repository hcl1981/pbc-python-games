#!/usr/bin/env python3
"""Setzt jeden PBC+, der am Rechner hängt oder angesteckt wird, auf die Werks-Firmware.

    python3 werkzeuge/werksflasher.py [werks-firmware.uf2]             Fenster mit Schalter
    python3 werkzeuge/werksflasher.py --konsole [werks-firmware.uf2]   ohne Fenster, bis Strg+C

    python3 werkzeuge/werksflasher.py --einbetten [werks-firmware.uf2] [ziel.py]
                                    schreibt eine Fassung dieses Programms, die die
                                    Firmware in sich trägt (eine einzige Datei zum Weitergeben)

Windows und Linux. Braucht pyserial (pip install pyserial).

Welche Firmware: Ohne Dateiangabe holt das Programm beim Start die neueste Werks-Firmware
von GitHub (Releases von hcl1981/pbc-python-games) und merkt sie sich im Benutzerordner.
Geht das nicht (kein Netz) oder steht --offline dabei, nimmt es die eingebaute Firmware,
sonst die neueste werks-firmware_*.uf2 neben diesem Repo oder im aktuellen Ordner.

Solange das Werkzeug aktiv ist:

* Ein PBC+ im Bootmodus (Laufwerk des RP2350; neue Geräte ohne Firmware landen von selbst
  dort, sonst BOOTSEL beim Einstecken halten) bekommt die UF2 und startet neu.
* Ein PBC+ mit MicroPython wird über USB angehalten, in den Bootmodus geschickt und dann
  bespielt. Vorher wird geprüft, dass es wirklich ein PBC+ ist.
* Ein Gerät, auf dem ein Arduino-Sketch läuft, wird ebenfalls umgeschaltet (Port kurz mit
  1200 Baud öffnen) und bespielt. Das trifft JEDES Board mit der USB-Kennung von
  Raspberry Pi, nicht nur den PBC+.
* C-Firmwares (PBCemu, SPARKADE, die Emulatoren) haben kein USB: dort hilft nur der
  BOOTSEL-Knopf.

Ein Gerät wird je Einstecken einmal bespielt. Wer es abzieht und wieder ansteckt, bekommt
es erneut bespielt. ACHTUNG: Die Werks-Firmware ersetzt das ganze Dateisystem des Geräts.
Im Bootmodus lässt sich ein PBC+ nicht von einem anderen RP2350-Board unterscheiden.
"""
import base64, glob, json, os, queue, subprocess, sys, threading, time, urllib.request, zlib

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    serial = None

HERE = os.path.dirname(os.path.abspath(__file__))
WINDOWS = os.name == 'nt'
VID_RPI = 0x2E8A
PID_MICROPYTHON = 0x0005
WARTEN_NACH_FLASH = 40          # s, in denen das bespielte Gerät wieder auftauchen darf
WARTEN_AUF_LAUFWERK = 20        # s zwischen Umschalten und Erscheinen des Laufwerks
RELEASES = 'https://api.github.com/repos/hcl1981/pbc-python-games/releases?per_page=30'
EINGEBAUT = None                # (name, base64 von zlib), gesetzt von --einbetten


def firmware_suchen():
    treffer = []
    for ordner in (os.getcwd(), os.path.join(HERE, '..'), os.path.join(HERE, '..', '..')):
        treffer += glob.glob(os.path.join(ordner, 'werks-firmware*.uf2'))
    return os.path.abspath(max(treffer, key=os.path.getmtime)) if treffer else None


def uf2_laden(pfad):
    """Liest eine UF2 und gibt (name, bytes) zurück."""
    with open(pfad, 'rb') as f:
        daten = f.read()
    if daten[:8] != b'UF2\n\x57\x51\x5d\x9e' or len(daten) % 512:
        raise ValueError('%s ist keine UF2-Datei' % pfad)
    return os.path.basename(pfad), daten


def _uf2_pruefen(daten, name):
    if daten[:8] != b'UF2\n\x57\x51\x5d\x9e' or len(daten) % 512:
        raise ValueError('%s ist keine UF2-Datei' % name)


def firmware_von_github(log=lambda s: None):
    """Neueste Werks-Firmware aus den Releases: (name, bytes) oder None."""
    try:
        anfrage = urllib.request.Request(RELEASES, headers={'User-Agent': 'pbc-werksflasher',
                                                           'Accept': 'application/vnd.github+json'})
        with urllib.request.urlopen(anfrage, timeout=10) as r:
            liste = json.load(r)
        for rel in liste:                                   # neueste zuerst
            if rel.get('draft') or rel.get('prerelease'):
                continue
            for a in rel.get('assets', []):
                name = os.path.basename(a['name'])
                if not (name.startswith('werks-firmware') and name.endswith('.uf2')):
                    continue
                basis = os.environ.get('LOCALAPPDATA') if WINDOWS else \
                    os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache')
                ordner = os.path.join(basis or os.path.expanduser('~'), 'pbc-werksflasher')
                ablage = os.path.join(ordner, name)
                if os.path.exists(ablage) and os.path.getsize(ablage) == a['size']:
                    with open(ablage, 'rb') as f:
                        daten = f.read()
                else:
                    log('Lade %s von GitHub …' % name)
                    anfrage = urllib.request.Request(a['browser_download_url'],
                                                     headers={'User-Agent': 'pbc-werksflasher'})
                    with urllib.request.urlopen(anfrage, timeout=60) as r:
                        daten = r.read()
                    if len(daten) != a['size']:
                        raise ValueError('%s unvollständig geladen' % name)
                    _uf2_pruefen(daten, name)
                    os.makedirs(ordner, exist_ok=True)
                    with open(ablage + '.neu', 'wb') as f:
                        f.write(daten)
                    os.replace(ablage + '.neu', ablage)
                _uf2_pruefen(daten, name)
                return '%s (GitHub, %s)' % (name, rel.get('tag_name', '?')), daten
        log('Auf GitHub ist keine Werks-Firmware veröffentlicht.')
    except Exception as e:                                  # Netz, GitHub, Platte: alles kein Beinbruch
        log('GitHub nicht erreichbar (%s).' % e)
    return None


def eingebaute_firmware():
    if not EINGEBAUT:
        return None
    return EINGEBAUT[0] + ' (eingebaut)', zlib.decompress(base64.b64decode(EINGEBAUT[1]))


def einbetten(uf2, ziel):
    name, daten = uf2_laden(uf2)
    with open(os.path.abspath(__file__), encoding='utf-8') as f:
        quelle = f.read()
    marke = '\nif __name__ == ' + "'__main__':"
    kopf, fuss = quelle.rsplit(marke, 1)
    kopf = kopf.split('\n# ---- eingebaute Firmware')[0]         # eine ältere Einbettung ersetzen
    b64 = base64.b64encode(zlib.compress(daten, 9)).decode()
    zeilen = '\n'.join(b64[i:i + 100] for i in range(0, len(b64), 100))
    with open(ziel, 'w', encoding='utf-8', newline='\n') as f:
        f.write(kopf + '\n# ---- eingebaute Firmware\nEINGEBAUT = (%r, \'\'\'\n%s\n\'\'\')\n' % (name, zeilen)
                + marke + fuss)
    print('%s: %d Bytes, enthält %s (%d Bytes)' % (ziel, os.path.getsize(ziel), name, len(daten)))


# ---------------------------------------------------------------- Laufwerke im Bootmodus

def _ist_bootlaufwerk(pfad):
    try:
        with open(os.path.join(pfad, 'INFO_UF2.TXT'), 'r', errors='replace') as f:
            return 'RP2350' in f.read(512)
    except OSError:
        return False


def _mounts():
    aus = {}
    try:
        with open('/proc/mounts') as f:
            for z in f:
                t = z.split()
                if len(t) > 2 and t[2] in ('vfat', 'msdos'):
                    aus[os.path.realpath(t[0])] = t[1].encode().decode('unicode_escape')
    except OSError:
        pass
    return aus


def bootlaufwerke(log=lambda s: None):
    """Liste der Wurzelordner aller RP2350-Bootlaufwerke."""
    if WINDOWS:
        import ctypes
        k = ctypes.windll.kernel32
        k.SetErrorMode(1)                                   # keine „Kein Datenträger“-Fenster
        maske = k.GetLogicalDrives()
        aus = []
        for i in range(2, 26):
            w = '%c:\\' % (65 + i)
            if maske >> i & 1 and k.GetDriveTypeW(w) == 2 and _ist_bootlaufwerk(w):
                aus.append(w)
        return aus
    m = _mounts()
    for teil in glob.glob('/dev/disk/by-label/RP2350*') + glob.glob('/dev/disk/by-label/RPI-RP2*'):
        geraet = os.path.realpath(teil)
        if geraet not in m:                                 # nicht von selbst eingehängt
            try:
                subprocess.run(['udisksctl', 'mount', '-b', geraet, '--no-user-interaction'],
                               capture_output=True, timeout=15)
            except (OSError, subprocess.TimeoutExpired) as e:
                log('Kann %s nicht einhängen: %s' % (geraet, e))
            m = _mounts()
    return [p for p in m.values() if _ist_bootlaufwerk(p)]


def uf2_kopieren(uf2, laufwerk, fortschritt=lambda anteil: None):
    daten = uf2[1]
    ziel = os.path.join(laufwerk, 'werk.uf2')
    geschrieben = 0
    try:
        with open(ziel, 'wb', buffering=0) as f:
            while geschrieben < len(daten):
                geschrieben += f.write(daten[geschrieben:geschrieben + 65536])
                fortschritt(geschrieben / len(daten))
            os.fsync(f.fileno())
    except OSError:
        # Der RP2350 startet neu, sobald der letzte Block da ist; das Laufwerk
        # verschwindet dann mitten im Abschluss. Ein Fehler ist es nur davor.
        if geschrieben < len(daten):
            raise


# ---------------------------------------------------------------- Geräte mit laufender Firmware

def ports():
    """Serielle Ports von Raspberry-Pi-Geräten: {name: (pid, seriennummer)}."""
    if serial is None:
        return {}
    return {p.device: (p.pid, p.serial_number or '') for p in list_ports.comports()
            if p.vid == VID_RPI}


def _bis(s, marke, sek):
    ende, buf = time.time() + sek, b''
    while time.time() < ende:
        buf += s.read(256)
        if marke in buf:
            return buf
    return None


def micropython_umschalten(port):
    """Schickt einen PBC+ mit MicroPython in den Bootmodus. Ergebnis: (ok, meldung)."""
    with serial.Serial(port, 115200, timeout=0.1, write_timeout=2) as s:
        for _ in range(6):                                  # laufendes Programm anhalten
            s.write(b'\r\x03\x03')
            if _bis(s, b'>>> ', 0.8):
                break
        else:
            return False, 'antwortet nicht'
        time.sleep(0.2)
        s.reset_input_buffer()
        # eine Zeile je Befehl: die REPL rückt nach „try:“ von selbst ein
        s.write(b"import sys\r\n")
        s.write(b"exec(\"try:\\n import pbc\\n _p='ja'\\nexcept:\\n _p='nein'\")\r\n")
        s.write(b"print('<<'+sys.implementation._machine+'|'+_p+'>>')\r\n")
        aus = _bis(s, b'>>\r\n', 3)
        if not aus or b"<<" not in aus.replace(b"'<<'", b''):
            return False, 'antwortet nicht verständlich'
        name, pbc = aus.replace(b"'<<'", b'').split(b'<<')[-1].split(b'>>')[0].decode('utf-8', 'replace').split('|')
        if 'PicoBoy' not in name and pbc != 'ja':
            return False, 'kein PBC+ („%s“)' % name
        try:
            s.write(b'import machine; machine.bootloader()\r\n')
            s.flush()
            time.sleep(0.3)                                 # erst ankommen lassen, dann schließen
        except (OSError, serial.SerialException):
            pass                                            # das Gerät ist schon weg
    return True, name


def arduino_umschalten(port):
    s = serial.Serial()
    s.port, s.baudrate = port, 1200
    s.open()
    try:
        s.dtr = False
    finally:
        s.close()
    return True, 'Arduino-Sketch'


# ---------------------------------------------------------------- Ablauf

class Flasher:
    """Ein Aufruf von schritt() sieht einmal nach und erledigt, was ansteht."""

    def __init__(self, uf2, log, fortschritt=lambda a: None):
        self.uf2, self.log, self.fortschritt = uf2, log, fortschritt
        self.zaehler = 0
        self.vergessen()

    def vergessen(self):
        self.bekannt = {}           # port -> Zahl der Fehlversuche oder None (erledigt)
        self.laufwerke = set()      # schon behandelte Bootlaufwerke
        self.umgeschaltet = []      # [(seriennummer, zeit)] wartet auf sein Laufwerk
        self.erwartet = []          # [(seriennummer oder None, frist)] frisch bespielt

    def schritt(self):
        jetzt = time.time()
        self.umgeschaltet = [u for u in self.umgeschaltet if jetzt - u[1] < WARTEN_AUF_LAUFWERK]
        self.erwartet = [e for e in self.erwartet if e[1] > jetzt]

        da = bootlaufwerke(self.log)
        self.laufwerke &= set(da)
        for lw in da:
            if lw in self.laufwerke:
                continue
            self.laufwerke.add(lw)
            sn = self.umgeschaltet.pop(0)[0] if self.umgeschaltet else None
            self.log('Bootmodus an %s: schreibe Werks-Firmware …' % lw)
            try:
                uf2_kopieren(self.uf2, lw, self.fortschritt)
            except OSError as e:
                self.log('  FEHLER beim Schreiben: %s' % e)
                continue
            self.zaehler += 1
            self.erwartet.append((sn, time.time() + WARTEN_NACH_FLASH))
            self.log('  fertig, Gerät Nr. %d startet neu. Es kann abgezogen werden.' % self.zaehler)

        p = ports()
        for name in [n for n in self.bekannt if n not in p]:
            del self.bekannt[name]
        for name, (pid, sn) in p.items():
            if name in self.bekannt and self.bekannt[name] is None:
                continue
            if name not in self.bekannt:
                treffer = [e for e in self.erwartet if e[0] == sn and sn] or \
                          [e for e in self.erwartet if e[0] is None]
                if treffer:                                 # eben bespielt und wieder da
                    self.erwartet.remove(treffer[0])
                    self.bekannt[name] = None
                    continue
                self.bekannt[name] = 0
            try:
                ok, text = (micropython_umschalten if pid == PID_MICROPYTHON else arduino_umschalten)(name)
            except (OSError, serial.SerialException) as e:
                ok, text = None, str(e)
            if ok:
                self.bekannt[name] = None
                self.umgeschaltet.append((sn, time.time()))
                self.log('%s: %s, schalte in den Bootmodus.' % (name, text))
            elif ok is None and self.bekannt[name] < 4:     # Port noch belegt: gleich nochmal
                self.bekannt[name] += 1
            else:
                self.bekannt[name] = None
                self.log('%s: %s, bleibt unberührt.' % (name, text))


def konsole(uf2):
    if not uf2:
        raise SystemExit('Keine Werks-Firmware: weder von GitHub noch eingebaut noch als Datei.')
    fl = Flasher(uf2, lambda s: print(time.strftime('%H:%M:%S'), s, flush=True))
    print('Aktiv mit %s\nJeder PBC+ am Rechner wird jetzt überschrieben. Ende mit Strg+C.' % uf2[0])
    try:
        while True:
            fl.schritt()
            time.sleep(0.7)
    except KeyboardInterrupt:
        print('\nBeendet, %d Gerät(e) bespielt.' % fl.zaehler)


def fenster(uf2, online=False):
    import tkinter as tk
    from tkinter import filedialog, scrolledtext

    w = tk.Tk()
    w.title('PBC+ Werks-Flasher')
    meldungen = queue.Queue()
    aktiv = threading.Event()
    ende = threading.Event()
    fl = Flasher(uf2, lambda s: meldungen.put(('log', s)),
                 lambda a: meldungen.put(('anteil', a)))

    datei = tk.StringVar(value=uf2[0] if uf2 else '(keine Werks-Firmware gefunden)')
    stand = tk.StringVar(value='Aus')

    oben = tk.Frame(w)
    oben.pack(fill='x', padx=10, pady=(10, 4))
    tk.Label(oben, textvariable=datei, anchor='w').pack(side='left', fill='x', expand=True)

    def waehlen():
        f = filedialog.askopenfilename(filetypes=[('UF2', '*.uf2')])
        if f:
            try:
                fl.uf2 = uf2_laden(f)
            except (OSError, ValueError) as e:
                meldungen.put(('log', str(e)))
                return
            datei.set(f)

    tk.Button(oben, text='Datei …', command=waehlen).pack(side='right')

    def schalten():
        if aktiv.is_set():
            aktiv.clear()
            knopf.config(text='Aktivieren', bg='#2e7d32', activebackground='#388e3c')
            stand.set('Aus')
        elif fl.uf2:
            aktiv.set()
            knopf.config(text='Anhalten', bg='#c62828', activebackground='#d32f2f')
            stand.set('AKTIV: jeder PBC+ am Rechner wird überschrieben')

    knopf = tk.Button(w, text='Aktivieren', command=schalten, fg='white', bg='#2e7d32',
                      activebackground='#388e3c', activeforeground='white',
                      font=('TkDefaultFont', 16, 'bold'), height=2)
    knopf.pack(fill='x', padx=10, pady=8)
    tk.Label(w, textvariable=stand, anchor='w').pack(fill='x', padx=10)
    text = scrolledtext.ScrolledText(w, width=80, height=16, state='disabled')
    text.pack(fill='both', expand=True, padx=10, pady=10)

    def arbeiten():
        war_aktiv = False
        while not ende.is_set():
            if aktiv.is_set():
                try:
                    fl.schritt()
                except Exception as e:                      # das Fenster soll nicht stehen bleiben
                    meldungen.put(('log', 'FEHLER: %r' % e))
                war_aktiv = True
            elif war_aktiv:
                fl.vergessen()
                war_aktiv = False
            time.sleep(0.7)

    def anzeigen():
        try:
            while True:
                art, wert = meldungen.get_nowait()
                if art == 'datei':
                    datei.set(wert)
                elif art == 'log':
                    text.config(state='normal')
                    text.insert('end', time.strftime('%H:%M:%S ') + wert + '\n')
                    text.see('end')
                    text.config(state='disabled')
                    if aktiv.is_set():
                        stand.set('AKTIV: jeder PBC+ am Rechner wird überschrieben   (bespielt: %d)' % fl.zaehler)
                elif aktiv.is_set() and wert < 1:
                    stand.set('schreibe … %d %%' % (wert * 100))
        except queue.Empty:
            pass
        w.after(150, anzeigen)

    if serial is None:
        meldungen.put(('log', 'pyserial fehlt (pip install pyserial): nur Geräte im Bootmodus werden bespielt.'))
    def holen():
        neu = firmware_von_github(lambda s: meldungen.put(('log', s)))
        if neu:
            fl.uf2 = neu
            meldungen.put(('datei', neu[0]))
            meldungen.put(('log', 'Benutze %s.' % neu[0]))
        elif fl.uf2:
            meldungen.put(('log', 'Benutze %s.' % fl.uf2[0]))

    if online:
        threading.Thread(target=holen, daemon=True).start()
    threading.Thread(target=arbeiten, daemon=True).start()
    anzeigen()
    w.protocol('WM_DELETE_WINDOW', lambda: (ende.set(), w.destroy()))
    w.mainloop()


def main():
    arg = sys.argv[1:]
    kons = '--konsole' in arg
    arg = [a for a in arg if not a.startswith('--')]
    if '-h' in arg or '--help' in sys.argv:
        raise SystemExit(__doc__)
    if '--einbetten' in sys.argv:
        quelle = arg[0] if arg else firmware_suchen()
        if not quelle:
            raise SystemExit('Keine werks-firmware*.uf2 gefunden, bitte als Argument angeben.')
        ziel = arg[1] if len(arg) > 1 else os.path.splitext(quelle)[0].replace('werks-firmware', 'werksflasher') + '.py'
        return einbetten(quelle, ziel)
    online = not arg and '--offline' not in sys.argv
    uf2 = None if arg else eingebaute_firmware()
    pfad = arg[0] if arg else (None if uf2 else firmware_suchen())
    if pfad:
        try:
            uf2 = uf2_laden(pfad)
        except (OSError, ValueError) as e:
            raise SystemExit(str(e))
    if kons:
        if not uf2 and not online:
            raise SystemExit('Keine werks-firmware*.uf2 gefunden, bitte als Argument angeben.')
        if serial is None:
            print('pyserial fehlt (pip install pyserial): nur Geräte im Bootmodus werden bespielt.')
        if online:
            uf2 = firmware_von_github(print) or uf2
        konsole(uf2)
    else:
        fenster(uf2, online)


if __name__ == '__main__':
    main()
