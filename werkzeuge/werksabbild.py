#!/usr/bin/env python3
"""Baut eine UF2 mit MicroPython, Startmenü und allen Spielen ("Werks-Firmware").

    PBC_EMU=.../pbconpc python3 werkzeuge/werksabbild.py micropython-PBC_PLUS.uf2 werks-firmware_1_2.uf2 [Fassung]

    PBC_EMU=.../pbconpc python3 werkzeuge/werksabbild.py --schul micropython-PBC_PLUS.uf2 schul-firmware_1_2.uf2 [Fassung]

Mit --schul entsteht die Schul-Firmware: MicroPython und das Startmenü, aber keine Spiele.

Die Fassung (hier 1.2) wird aus dem Dateinamen gelesen oder als drittes Argument gegeben. Sie
steht auf dem Gerät in der Datei werk.txt (PBC-WERK:1.2:<Prüfsumme> oder PBC-SCHUL:…), zusammen
mit einer Prüfsumme über alle Dateien; daran erkennt werksflasher.py, dass ein Gerät noch im
Auslieferungszustand ist.

Ablauf: Die Firmware startet im Emulator PBConPC auf einem leeren Flash und legt
dort ihr Dateisystem an; main.py (Startmenü) und alle *.py, *.png und *.bin der
obersten Ebene werden hineinkopiert. Die UF2 enthält dann die Firmware und den ganzen
Dateisystem-Bereich. Beim Aufspielen wird das Dateisystem des Geräts vollständig
ersetzt: alle Programme, Bilder und Highscores darauf sind danach weg.
"""
import glob, os, re, struct, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
FLASH = 0x1000000                       # 16 MB
ARM_S = 0xe48bff59                      # UF2-Familie RP2350 ARM-S


def main(fw_uf2, out, fassung, schul=False):
    art = 'SCHUL' if schul else 'WERK'
    os.environ['PBC_UF2'] = os.path.abspath(fw_uf2)
    import emu
    emu.UF2 = os.path.abspath(fw_uf2)
    tmp = tempfile.mkdtemp(prefix='werk-')
    flash = os.path.join(tmp, 'werk.flash')
    start = os.path.join(tmp, 'main.py')
    open(start, 'w').write('import pbc\npbc.menu()\n')
    r = emu.Repl(flash)
    r.put(start)
    for f in [] if schul else sorted(sum((glob.glob(os.path.join(HERE, '..', m)) for m in ('*.py', '*.png', '*.bin')), [])):
        r.put(f)
    import werksflasher                                     # Prüfsumme so, wie das Gerät sie rechnet
    summe = r.run(werksflasher.GERAETECODE).split('|')[-1].split('>>')[0]
    assert len(summe) == 16 and summe != '?', summe
    text = 'PBC-%s:%s:%s\n' % (art, fassung, summe)
    marke = os.path.join(tmp, 'werk.txt')
    open(marke, 'w').write(text)
    r.put(marke)
    r.close()
    image = open(flash, 'rb').read()
    assert len(image) == FLASH, len(image)
    fs = next(a for a in range(0, FLASH, 4096) if image[a + 8:a + 16] == b'littlefs')

    fw = open(fw_uf2, 'rb').read()
    blocks = [fw[i:i + 512] for i in range(0, len(fw), 512)]
    other = [b for b in blocks if struct.unpack('<I', b[28:32])[0] != ARM_S]      # the E10 workaround block
    data = []
    for b in blocks:
        if struct.unpack('<I', b[28:32])[0] == ARM_S:
            addr = struct.unpack('<I', b[12:16])[0]
            assert image[addr - 0x10000000:addr - 0x10000000 + 256] == b[32:288], hex(addr)
            data.append((addr, b[32:288]))
    data += [(0x10000000 + a, image[a:a + 256]) for a in range(fs, FLASH, 256)]
    res = b''.join(other)
    for i, (addr, pay) in enumerate(data):
        res += struct.pack('<8I', 0x0A324655, 0x9E5D5157, 0x2000, addr, 256, i, len(data), ARM_S)
        res += pay + b'\0' * 220 + struct.pack('<I', 0x0AB16F30)
    open(out, 'wb').write(res)
    assert text.encode() in image[fs:]
    print('%s: %d Bytes, Fassung %s %s, Dateisystem ab 0x%x' % (out, len(res), art, fassung + ':' + summe, fs))


if __name__ == '__main__':
    arg = [a for a in sys.argv[1:] if a != '--schul']
    if len(arg) not in (2, 3):
        sys.exit(__doc__)
    m = re.search(r'(\d+(?:[._]\d+)+)\.uf2$', arg[1])
    fassung = arg[2] if len(arg) == 3 else m and m.group(1).replace('_', '.')
    if not fassung:
        sys.exit('Fassung nicht aus dem Dateinamen lesbar, bitte als drittes Argument angeben.')
    main(arg[0], arg[1], fassung, '--schul' in sys.argv)
