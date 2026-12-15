# PBC+ Python Games

Sieben Spiele für den **PicoBoy Color Plus** (RP2350, Display 240×280), geschrieben in
MicroPython. Jedes Spiel ist eine einzelne `.py`-Datei mit ein paar Bildern. Sechs sind für
ein Gerät, **Jump 'n Bump (2P)** ist für zwei Geräte am Link-Kabel.

![Die sieben Titelbilder](bilder/titel.png)

| Spiel | Datei | Was es ist |
|---|---|---|
| **Pictris** | `pictris.py` | Fallblock-Puzzle, Schacht 10×19, sieben Teile, Schattenteil, Level |
| **Sclange** | `sclange.py` | Schlange auf 13×13 Feldern, Apfel und Bonus-Pflaume |
| **Tabman** | `tabman.py` | Labyrinth auf einer Leiterplatte: ein Roboter sammelt Datenpunkte, drei Bugs jagen ihn |
| **Comet Combat** | `comet.py` | Raumschiff mit Trägheit zerschießt Kometen, Wellen mit steigendem Tempo |
| **Chess 2000** | `chess2000.py` | Schach gegen den Computer (drei Stärken) oder zu zweit am selben Gerät |
| **W'n'R** | `wnr.py` | Watch 'n' Repeat: Folgen merken und wiederholen, Varianten Classic, Reverse, Blind |
| **Jump 'n Bump (2P)** | `jumpnbump (2P).py` | zwei Hasen auf zwei Geräten: wer dem anderen auf den Kopf springt, bekommt den Punkt |

Pictris, Sclange und Tabman sind Neufassungen der Spiele aus der Sammlung „PicoPacC“ für den
älteren PicoBoy Color ([hcl1981/picoboycolor](https://github.com/hcl1981/picoboycolor)).
W'n'R und Chess 2000 gibt es als Zweispieler-Spiele über Kabel in
[pbc-i2collection](https://github.com/hcl1981/pbc-i2collection); hier sind es eigene
Fassungen für ein Gerät.

## Aufspielen

1. Auf dem PBC+ muss die aktuelle MicroPython-Firmware laufen (in PBC+ Studio:
   *Dateien → MicroPython installieren…*, [pbcstudio.de](https://pbcstudio.de)).
2. Alle `.py`-, `.png`- und `.bin`-Dateien aus diesem Ordner (nur die oberste Ebene) in das
   Wurzelverzeichnis des Geräts kopieren, zum Beispiel mit PBC+ Studio (*Dateien verwalten…*),
   mit `mpremote cp *.py *.png *.bin :` oder unter Linux mit `python3 werkzeuge/aufspielen.py`. Wer nur ein Spiel will, kopiert `name.py` und alle
   `name_*.png` (bei Jump 'n Bump: `jumpnbump (2P).py`, `jumpnbump_titel.png` und
   `jumpnbump_daten.bin`).
3. Das Startmenü installieren (PBC+ Studio: *Dateien → Startmenü installieren…*). Nach dem
   Einschalten erscheinen die Spiele in der Liste.

Alle Dateien zusammen belegen rund 460 KB. Highscores stehen in `name.hi`, die laufende
Schachpartie in `chess2000.sav`; die Spiele legen diese Dateien selbst an.

## Steuerung

Bei allen Spielen ist **B** die Haupttaste: Sie startet auf dem Titelbild und führt nach
Game Over zurück zum Titel. Eine Pause gibt es nicht, und ein Spiel verlässt man mit dem
Reset-Knopf des Geräts (danach erscheint wieder das Startmenü). **A** ist nur in drei Spielen
belegt.

Jump 'n Bump braucht die MicroPython-Firmware ab dem 10.12.2026 (Modul `link`) und ein
USB-C-Kabel, bei dem D+, D− und GND verbunden sind, VBUS aber nicht. Solange es läuft, ist
USB am Gerät aus; es muss also auf beiden Geräten gespeichert und dort aus dem Startmenü
gestartet werden.

| Spiel | Steuerung |
|---|---|
| Pictris | links/rechts schieben, runter schnell fallen, B oder hoch drehen, A andersherum drehen, Joystick-Mitte fallen lassen |
| Sclange | Joystick in vier Richtungen |
| Tabman | Joystick; die Richtung wird bis zur nächsten Abzweigung vorgemerkt |
| Comet Combat | links/rechts drehen, A oder hoch Schub, B schießen, Joystick-Mitte oder runter Notsprung |
| Chess 2000 | Joystick bewegt den Cursor, B wählt und setzt, A hebt auf oder öffnet das Menü (Resume, Undo, New game, Exit) |
| W'n'R | Joystick drückt die vier Tasten; auf dem Titel wählt links/rechts die Variante |
| Jump 'n Bump (2P) | links/rechts laufen; hoch, A oder B springen |

## Die Spiele

### Pictris
![Pictris](bilder/pictris.png)

Punkte für 1 bis 4 abgeräumte Reihen: 40 / 100 / 300 / 1200 mal (Level + 1). Nach je
15 Teilen steigt das Level, die Fallzeit sinkt auf das 0,8-fache.

### Sclange
![Sclange](bilder/sclange.png)

Punkte = Länge − 3 + Bonus. Die Pflaume liegt nur kurz da und bringt 4 Punkte. Die Schlange
wird mit jedem Segment schneller.

### Tabman
![Tabman](bilder/tabman.png)

Fünf Karten in vier Platinenfarben, danach wiederholen sie sich mit höherem Tempo.
Datenpunkt 10, Chip 50, gefangener Bug 200 / 400 / 800. Alle 10 000 Punkte ein Extra-Roboter.

### Comet Combat
![Comet Combat](bilder/comet.png)

Ein Treffer zerlegt große Kometen in zwei mittlere und mittlere in zwei kleine. Ab und zu
quert eine Sonde das Feld und schießt. Drei Leben, alle 10 000 Punkte eines dazu.

### Chess 2000
![Chess 2000](bilder/chess2000.png)

Vollständige Regeln: Rochade, en passant, Umwandlung mit Auswahl, Matt, Patt, 50-Züge-Regel,
dreifache Stellungswiederholung, ungenügendes Material. Der Computer rechnet je nach Stärke
bis etwa 1,5, 5 oder 12 Sekunden. Die Partie wird nach jedem Zug gespeichert („Continue“).

### W'n'R
![W'n'R](bilder/wnr.png)

Das Gerät spielt eine Folge vor, die mit jeder Runde um eins wächst und schneller wird. Ein
Fehler oder vier Sekunden Zögern beenden das Spiel. In *Reverse* gibt man die Folge rückwärts
ein, in *Blind* erklingen ab Runde 5 nur noch die Töne.

### Jump 'n Bump (2P)
![Jump 'n Bump](bilder/jumpnbump.png)

Das Spiel von Brainchild Design (1998) mit Originalgrafik, Originallevel und der
Originalbewegung (Eis, Wasser, Sprungfeder), aus dem GPL-Quelltext nach MicroPython
übertragen. Jedes Gerät zeigt den Ausschnitt um den eigenen Hasen: weiß ist das eine Gerät,
braun das andere, wer welcher ist, ergibt sich von selbst. Wer von oben getroffen wird,
zerplatzt und steigt woanders wieder ein. Gewonnen hat, wer zuerst 25 Treffer hat; B startet
danach die nächste Runde. Ohne zweites Gerät kann man allein herumhüpfen.

Weggelassen gegenüber dem Original: Musik und Klänge (nur einfache Töne), Schmetterlinge,
Fliegen, Rauch, Wasserspritzer und bleibende Flecken.

## Werks-Firmware und Schul-Firmware

Die **Werks-Firmware** ist eine einzige UF2 mit MicroPython, dem Startmenü und allen Spielen,
so wie der PBC+ ausgeliefert wird. Die **Schul-Firmware** ist dasselbe ohne Spiele: MicroPython
und das Startmenü, das die selbst gespeicherten Programme zeigt. Beide liegen unter
[Releases](https://github.com/hcl1981/pbc-python-games/releases) als
`werks-firmware_<Fassung>.uf2` und `schul-firmware_<Fassung>.uf2`. Aufspielen wie jede UF2
(BOOTSEL halten, einstecken, Datei auf das Laufwerk ziehen). **Beide ersetzen das ganze
Dateisystem des Geräts**, eigene Programme und Bestwerte sind danach weg.

**PBC+ Autoflash** (`werkzeuge/autoflash.py`) macht das am laufenden Band: Solange es aktiviert ist, wird jeder
PBC+, der am Rechner hängt oder angesteckt wird, auf die gewählte Firmware gesetzt (Windows
und Linux, braucht Python und `pyserial`). Im Fenster wählt man die Firmware: Werks- und
Schul-Firmware, dazu die übrigen Firmwares für den PBC+ (PBC-08, PBCemu, SPARKADE, Spiele) und
Flash-Nuke, das den ganzen Speicher löscht. Es holt sich beim Start die neueste Fassung aus den Releases. Damit lassen
sich Geräte auch zurücksetzen: Unberührt bleibt nur, wer die gewählte Firmware in dieser
Fassung hat und dessen Dateien unverändert sind (Marke und Prüfsumme in `werk.txt`); sobald
eine Datei dazugekommen, geändert oder gelöscht ist, wird neu bespielt.

Neue Fassung veröffentlichen: mit `werkzeuge/werksabbild.py` beide bauen (für die
Schul-Firmware mit `--schul`), dann
`gh release create werk-<Fassung> werks-firmware_<Fassung>.uf2 schul-firmware_<Fassung>.uf2`.

| Fassung | Inhalt |
|---|---|
| 1.1 | MicroPython mit Link-Kabel (`link`), dazu Jump 'n Bump (2P) |
| 1.0 | MicroPython, Startmenü und die sechs Spiele für ein Gerät |

## Stand

Die Spiele sind im Emulator [PBConPC](https://github.com/hcl1981/PBConPC) entwickelt und
geprüft. Töne, LEDs und die Bildrate am echten Gerät sind dort nicht beurteilbar. Jump 'n Bump
ist mit zwei per `--link` verbundenen PBConPC geprüft, auf zwei echten Geräten noch nicht.

Das Display hat runde Ecken (Radius 42 Pixel). Alle Anzeigen und Spielfelder sind so gelegt,
dass dort nichts Wichtiges liegt; `werkzeuge/ecken.py bild.png` markiert auf einem
Bildschirmfoto, was die Ecken verdecken.

## Ordner

| Ordner | Inhalt |
|---|---|
| oberste Ebene | die Spiele (`*.py`) und ihre Bilder (`name_*.png`): das gehört aufs Gerät |
| `grafik/` | Python-Skripte (Pillow), die alle Bilder neu erzeugen: `python3 grafik/name_grafik.py` |
| `grafik/roh/` | Rohbilder für Titel; `grafik/roh/jumpnbump/` sind die Originaldaten von Jump 'n Bump |
| `bilder/` | Bildschirmfotos für diese Seite |
| `werkzeuge/` | `aufspielen.py` (alle Spiele über USB aufs Gerät kopieren), `ecken.py` (runde Ecken prüfen), `werksabbild.py` (eine UF2 mit Firmware, Startmenü und allen Spielen bauen), `autoflash.py` (spielt diese UF2 auf jeden PBC+, der angesteckt wird; Windows und Linux), `emu.py` (Dateien in ein PBConPC-Abbild legen, Spiele mit Tastenskript starten; braucht `keydown`/`keyup` aus `pbconpc_keydown.patch`) |

## Grafiken und Schriften

- Alle Spielgrafiken, Logos und die Titelbilder von Tabman, Comet Combat, Chess 2000 und W'n'R
  werden von den Skripten in `grafik/` gezeichnet.
- Die Hintergründe der Titelbilder von Pictris und Sclange (`grafik/roh/`) stammen von einem
  Bildgenerator; `grafik/roh/tabman_platine.jpg` ebenfalls, es wird nicht mehr verwendet.
- Die Schachfiguren sind aus den Schachzeichen der Schrift DejaVu Sans abgeleitet.
- Logos und Beschriftungen sind mit Schriften des Rechners gesetzt, auf dem die Bilder erzeugt
  wurden: Px IBM BIOS (Oldschool PC Font Pack, int10h.org), DejaVu, Lato, Arial Black und
  Microgramma D Extended Bold. Fehlt eine Schrift, nehmen die Skripte eine der anderen, und
  das Logo sieht etwas anders aus.

## Lizenz

MIT, siehe [LICENSE](LICENSE). Ausnahme: **Jump 'n Bump** (`jumpnbump (2P).py`,
`jumpnbump_titel.png`, `jumpnbump_daten.bin`, `grafik/jumpnbump_grafik.py` und
`grafik/roh/jumpnbump/`) steht unter der GNU General Public License, Version 2 oder später
(`grafik/roh/jumpnbump/COPYING`). Grafik, Level und Spielmechanik stammen aus Jump 'n Bump,
Copyright (C) 1998 Brainchild Design.
