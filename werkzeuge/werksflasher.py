#!/usr/bin/env python3
"""Setzt jeden PBC+, der am Rechner hängt oder angesteckt wird, auf die Werks- oder Schul-Firmware.

    python3 werkzeuge/werksflasher.py [--schul] [firmware.uf2]             Fenster mit Schalter
    python3 werkzeuge/werksflasher.py --konsole [--schul] [firmware.uf2]   ohne Fenster, bis Strg+C
    python3 werkzeuge/werksflasher.py --einbetten [firmware.uf2 ...] [ziel.py]
                                    schreibt eine Fassung dieses Programms, die die
                                    Firmwares in sich trägt (eine einzige Datei zum Weitergeben)

Windows und Linux. Braucht pyserial (pip install pyserial).

Zwei Firmwares stehen zur Wahl (im Fenster umschaltbar, in der Konsole mit --schul):

* Werks-Firmware: MicroPython, Startmenü und alle Spiele, so wie der PBC+ ausgeliefert wird.
* Schul-Firmware: MicroPython und das Startmenü, aber keine Spiele.

Woher sie kommen: Ohne Dateiangabe holt das Programm beim Start die neueste Fassung von
GitHub (Releases von hcl1981/pbc-python-games) und merkt sie sich im Benutzerordner.
Geht das nicht (kein Netz) oder steht --offline dabei, nimmt es die eingebaute Firmware,
sonst die neueste werks-firmware_*.uf2 bzw. schul-firmware_*.uf2 neben diesem Repo oder im
aktuellen Ordner.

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

Das Werkzeug setzt Geräte auch zurück: Ein PBC+ mit MicroPython bleibt nur dann, wie er
ist, wenn er die gewählte Firmware in derselben Fassung hat UND sein Dateisystem unverändert
ist (Prüfsumme über alle Dateien; die Marke steht in werk.txt). Ist eine Datei dazugekommen,
geändert oder gelöscht, wird er neu bespielt. Mit --immer wird jedes Gerät bespielt. Im
Bootmodus und bei Arduino-Sketchen lässt sich der Stand nicht abfragen, dort wird immer
geschrieben.

Ein Gerät wird je Einstecken einmal bespielt. Wer es abzieht und wieder ansteckt, bekommt
es erneut bespielt (außer es ist schon auf dem Stand). ACHTUNG: Beide Firmwares ersetzen
das ganze Dateisystem des Geräts. Im Bootmodus lässt sich ein PBC+ nicht von einem anderen
RP2350-Board unterscheiden.
"""
import base64, glob, json, os, re, queue, subprocess, sys, threading, time, urllib.request, zlib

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
ARTEN = {'werk': ('Werks-Firmware', 'werks-firmware', 'WERK'),      # art: (Titel, Dateianfang, Marke)
         'schul': ('Schul-Firmware', 'schul-firmware', 'SCHUL')}
EINGEBAUT = {}                  # art -> (name, base64 von zlib), gesetzt von --einbetten


def firmware_suchen(art='werk'):
    treffer = []
    for ordner in (os.getcwd(), os.path.join(HERE, '..'), os.path.join(HERE, '..', '..')):
        treffer += glob.glob(os.path.join(ordner, ARTEN[art][1] + '*.uf2'))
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


def firmware_von_github(log=lambda s: None, art='werk'):
    """Neueste Firmware dieser Art aus den Releases: (name, bytes) oder None."""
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
                if not (name.startswith(ARTEN[art][1]) and name.endswith('.uf2')):
                    continue
                basis = os.environ.get('LOCALAPPDATA') if WINDOWS else \
                    os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache')
                ordner = os.path.join(basis or os.path.expanduser('~'), 'pbc-werksflasher')
                ablage = os.path.join(ordner, '%s_%s' % (a.get('id', 0), name))   # ersetzte Anhänge neu laden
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
        log('Auf GitHub ist keine %s veröffentlicht.' % ARTEN[art][0])
    except Exception as e:                                  # Netz, GitHub, Platte: alles kein Beinbruch
        log('GitHub nicht erreichbar (%s).' % e)
    return None


def fassung(uf2):
    """Marke einer Firmware (name, bytes), z. B. 'PBC-WERK:1.1:<Prüfsumme>': aus dem Dateisystem, sonst aus dem Namen."""
    if not uf2:
        return None
    d = uf2[1]
    nutz = b''.join(d[i + 32:i + 288] for i in range(0, len(d), 512))
    m = re.search(rb'PBC-(?:WERK|SCHUL):[0-9A-Za-z.]+(?::[0-9a-f]{16})?(?=\n)', nutz)
    if m:
        return m.group(0).decode()
    m = re.search(r'(\d+(?:[._]\d+)+)\.uf2', uf2[0])
    art = 'schul' if uf2[0].startswith(ARTEN['schul'][1]) else 'werk'
    return 'PBC-%s:%s' % (ARTEN[art][2], m.group(1).replace('_', '.')) if m else None


def art_von(uf2):
    return 'schul' if (fassung(uf2) or '').startswith('PBC-SCHUL') else 'werk'


def eingebaute_firmware(art='werk'):
    if art not in EINGEBAUT:
        return None
    return EINGEBAUT[art][0] + ' (eingebaut)', zlib.decompress(base64.b64decode(EINGEBAUT[art][1]))


def firmware_holen(art, online, log=lambda s: None):
    """GitHub, sonst eingebaut, sonst eine Datei aus der Nähe."""
    uf2 = firmware_von_github(log, art) if online else None
    uf2 = uf2 or eingebaute_firmware(art)
    if not uf2:
        pfad = firmware_suchen(art)
        try:
            uf2 = uf2_laden(pfad) if pfad else None
        except (OSError, ValueError) as e:
            log(str(e))
    return uf2


def einbetten(uf2s, ziel):
    with open(os.path.abspath(__file__), encoding='utf-8') as f:
        quelle = f.read()
    marke = '\nif __name__ == ' + "'__main__':"
    kopf, fuss = quelle.rsplit(marke, 1)
    kopf = kopf.split('\n# ---- eingebaute Firmware')[0]         # eine ältere Einbettung ersetzen
    teil = '\n# ---- eingebaute Firmware\n'
    for pfad in uf2s:
        uf2 = uf2_laden(pfad)
        b64 = base64.b64encode(zlib.compress(uf2[1], 9)).decode()
        zeilen = '\n'.join(b64[i:i + 100] for i in range(0, len(b64), 100))
        teil += 'EINGEBAUT[%r] = (%r, \'\'\'\n%s\n\'\'\')\n' % (art_von(uf2), uf2[0], zeilen)
        print('  enthält %s (%s, %d Bytes)' % (uf2[0], fassung(uf2), len(uf2[1])))
    with open(ziel, 'w', encoding='utf-8', newline='\n') as f:
        f.write(kopf + teil + marke + fuss)
    print('%s: %d Bytes' % (ziel, os.path.getsize(ziel)))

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


# Läuft auf dem Gerät: Name, Modul pbc, Marke aus werk.txt und eine Prüfsumme über das ganze
# Dateisystem (Namen, Größen, Inhalte; ohne werk.txt). werksabbild.py rechnet beim Bauen mit
# demselben Code und schreibt das Ergebnis in die Marke.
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


def micropython_umschalten(port, behalten=None):
    """Schickt einen PBC+ mit MicroPython in den Bootmodus. Ergebnis: (ok, meldung).
    Ist er genau im Zustand der Firmware mit der Marke behalten (Fassung und unverändertes
    Dateisystem), läuft er weiter: ('bleibt', meldung)."""
    with serial.Serial(port, 115200, timeout=0.1, write_timeout=2) as s:
        for _ in range(6):                                  # laufendes Programm anhalten
            s.write(b'\r\x03\x03')
            if _bis(s, b'>>> ', 0.8):
                break
        else:
            return False, 'antwortet nicht'
        time.sleep(0.2)
        s.reset_input_buffer()
        s.write(b'\x01')                                    # Roh-REPL: kein Echo, kein Einrücken
        if not _bis(s, b'CTRL-B to exit\r\n>', 3):
            return False, 'antwortet nicht verständlich'
        code = GERAETECODE.encode() + b'\x04'
        for i in range(0, len(code), 256):                  # nicht schneller, als das Gerät liest
            s.write(code[i:i + 256])
            time.sleep(0.01)
        aus = _bis(s, b'>>', 20)
        s.write(b'\x02')                                    # zurück in die normale REPL
        _bis(s, b'>>> ', 2)
        if not aus or b'<<' not in aus:
            return False, 'antwortet nicht verständlich'
        teile = aus.split(b'<<')[-1].split(b'>>')[0].decode('utf-8', 'replace').split('|')
        if len(teile) != 4:
            return False, 'antwortet nicht verständlich'
        name, pbc, werk, summe = teile
        if 'PicoBoy' not in name and pbc != 'ja':
            return False, 'kein PBC+ („%s“)' % name
        if behalten and behalten.count(':') == 2 and werk == behalten and summe == behalten.split(':')[2]:
            try:
                s.write(b'\x04')                             # Neustart, damit das Startmenü wieder läuft
                s.flush()
                time.sleep(0.3)
            except (OSError, serial.SerialException):
                pass
            titel = ARTEN['schul' if 'SCHUL' in behalten else 'werk'][0]
            return 'bleibt', 'ist im Auslieferungszustand (%s %s)' % (titel, behalten.split(':')[1])
        if behalten and werk.split(':')[:2] == behalten.split(':')[:2]:
            name += ', Dateien verändert'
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

    def __init__(self, uf2, log, fortschritt=lambda a: None, immer=False):
        self.uf2, self.log, self.fortschritt, self.immer = uf2, log, fortschritt, immer
        self.behalten = 0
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
            self.log('Bootmodus an %s: schreibe %s …' % (lw, self.uf2[0]))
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
                if pid == PID_MICROPYTHON:
                    ok, text = micropython_umschalten(name, None if self.immer else fassung(self.uf2))
                else:
                    ok, text = arduino_umschalten(name)
            except (OSError, serial.SerialException) as e:
                ok, text = None, str(e)
            if ok == 'bleibt':
                self.bekannt[name] = None
                self.behalten += 1
                self.log('%s: %s, bleibt, wie er ist.' % (name, text))
            elif ok:
                self.bekannt[name] = None
                self.umgeschaltet.append((sn, time.time()))
                self.log('%s: %s, schalte in den Bootmodus.' % (name, text))
            elif ok is None and self.bekannt[name] < 4:     # Port noch belegt: gleich nochmal
                self.bekannt[name] += 1
            else:
                self.bekannt[name] = None
                self.log('%s: %s, bleibt unberührt.' % (name, text))


def konsole(uf2, immer=False):
    if not uf2:
        raise SystemExit('Keine Firmware: weder von GitHub noch eingebaut noch als Datei.')
    fl = Flasher(uf2, lambda s: print(time.strftime('%H:%M:%S'), s, flush=True), immer=immer)
    print('Aktiv mit %s\nJeder PBC+ am Rechner wird jetzt überschrieben. Ende mit Strg+C.' % uf2[0])
    try:
        while True:
            fl.schritt()
            time.sleep(0.7)
    except KeyboardInterrupt:
        print('\nBeendet, %d Gerät(e) bespielt, %d waren unverändert.' % (fl.zaehler, fl.behalten))


def fenster(uf2, art='werk', online=False, immer=False):
    import tkinter as tk
    from tkinter import scrolledtext

    w = tk.Tk()
    w.title('PBC+ Werks-Flasher')
    meldungen = queue.Queue()
    aktiv = threading.Event()
    ende = threading.Event()
    fw = {art: uf2}                                         # art -> (name, bytes)
    fl = Flasher(uf2, lambda s: meldungen.put(('log', s)),
                 lambda a: meldungen.put(('anteil', a)), immer)

    wahl = tk.StringVar(value=art)
    datei = tk.StringVar()
    stand = tk.StringVar(value='Aus')

    def zeigen():
        """Die gewählte Art gilt ab sofort, auch mitten im Betrieb."""
        fl.uf2 = fw.get(wahl.get())
        datei.set(fl.uf2[0] if fl.uf2 else '(keine %s vorhanden)' % ARTEN[wahl.get()][0])
        if not fl.uf2 and aktiv.is_set():
            schalten()

    reihe = tk.Frame(w)
    reihe.pack(fill='x', padx=10, pady=(10, 0))
    for a in ARTEN:
        tk.Radiobutton(reihe, text=ARTEN[a][0], variable=wahl, value=a, command=zeigen,
                       font=('TkDefaultFont', 12, 'bold')).pack(side='left', padx=(0, 16))
    oben = tk.Frame(w)
    oben.pack(fill='x', padx=10, pady=4)
    tk.Label(oben, textvariable=datei, anchor='w').pack(side='left', fill='x', expand=True)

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
                    zeigen()
                elif art == 'log':
                    text.config(state='normal')
                    text.insert('end', time.strftime('%H:%M:%S ') + wert + '\n')
                    text.see('end')
                    text.config(state='disabled')
                    if aktiv.is_set():
                        stand.set('AKTIV: jeder PBC+ am Rechner wird überschrieben   (bespielt: %d, unverändert: %d)' % (fl.zaehler, fl.behalten))
                elif aktiv.is_set() and wert < 1:
                    stand.set('schreibe … %d %%' % (wert * 100))
        except queue.Empty:
            pass
        w.after(150, anzeigen)

    if serial is None:
        meldungen.put(('log', 'pyserial fehlt (pip install pyserial): nur Geräte im Bootmodus werden bespielt.'))
    def holen():
        for a in ARTEN:
            if a == art and uf2 and not online:             # ausdrücklich angegebene Datei
                continue
            neu = firmware_holen(a, online, lambda s: meldungen.put(('log', s)))
            if neu:
                fw[a] = neu
                meldungen.put(('log', '%s: %s' % (ARTEN[a][0], neu[0])))
            meldungen.put(('datei', a))

    zeigen()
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
        ziel = [a for a in arg if a.endswith('.py')]
        uf2s = [a for a in arg if not a.endswith('.py')] or \
            [f for f in (firmware_suchen(a) for a in ARTEN) if f]
        if not uf2s:
            raise SystemExit('Keine Firmware gefunden, bitte die UF2-Dateien als Argumente angeben.')
        m = re.search(r'firmware(.*)\.uf2$', uf2s[0])
        return einbetten(uf2s, ziel[0] if ziel else
                         os.path.join(os.path.dirname(uf2s[0]), 'werksflasher%s.py' % (m.group(1) if m else '')))
    art = 'schul' if '--schul' in sys.argv else 'werk'
    online = not arg and '--offline' not in sys.argv
    uf2 = None
    if arg:
        try:
            uf2 = uf2_laden(arg[0])
        except (OSError, ValueError) as e:
            raise SystemExit(str(e))
        if '--schul' not in sys.argv:
            art = art_von(uf2)
    if serial is None and kons:
        print('pyserial fehlt (pip install pyserial): nur Geräte im Bootmodus werden bespielt.')
    if kons:
        konsole(uf2 or firmware_holen(art, online, print), '--immer' in sys.argv)
    else:
        fenster(uf2, art, online, '--immer' in sys.argv)

if __name__ == '__main__':
    main()
