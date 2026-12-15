#!/usr/bin/env python3
"""Baut eine UF2 mit MicroPython, Startmenü und allen Spielen ("Werks-Firmware").

    PBC_EMU=.../pbconpc python3 werkzeuge/werksabbild.py micropython-PBC_PLUS.uf2 werks-firmware.uf2

Ablauf: Die Firmware startet im Emulator PBConPC auf einem leeren Flash und legt
dort ihr Dateisystem an; main.py (Startmenü) und alle *.py, *.png und *.bin der
obersten Ebene werden hineinkopiert. Die UF2 enthält dann die Firmware und den ganzen
Dateisystem-Bereich. Beim Aufspielen wird das Dateisystem des Geräts vollständig
ersetzt: alle Programme, Bilder und Highscores darauf sind danach weg.
"""
import glob, os, struct, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
FLASH = 0x1000000                       # 16 MB
ARM_S = 0xe48bff59                      # UF2-Familie RP2350 ARM-S


def main(fw_uf2, out):
    os.environ['PBC_UF2'] = os.path.abspath(fw_uf2)
    import emu
    emu.UF2 = os.path.abspath(fw_uf2)
    tmp = tempfile.mkdtemp(prefix='werk-')
    flash = os.path.join(tmp, 'werk.flash')
    start = os.path.join(tmp, 'main.py')
    open(start, 'w').write('import pbc\npbc.menu()\n')
    r = emu.Repl(flash)
    r.put(start)
    for f in sorted(sum((glob.glob(os.path.join(HERE, '..', m)) for m in ('*.py', '*.png', '*.bin')), [])):
        r.put(f)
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
    print('%s: %d Bytes, Dateisystem ab 0x%x' % (out, len(res), fs))


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
