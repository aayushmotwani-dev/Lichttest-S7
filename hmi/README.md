# Lichttest S7: local operator panel

A browser panel for the Python model in sim/. It is a simulation: no PLC, no PLCSIM, no hardware.

## Start

Double-click hmi/Start.cmd (Python on PATH). The panel opens on http://127.0.0.1:8765/ and only listens on this computer. Leave the console open; Ctrl+C stops it. Counters and the test history live in memory and are lost when the server stops.

## Try it

1. Keep LM-12 and Normal operation, start the test. Expect OK at 12 V, 0.350 A and 1000 lx.
2. Unload, load the next module, choose Dim LED and start. Expect NOK LUX_LOW at 480 lx against an 800 lx minimum. Press Place in reject box.
3. Results shows both tests. CSV exports the last 100 records.
4. Service needs the PIN (demo PIN 1200, or the LICHTTEST_PIN environment variable). It has manual mode, fault injection and calibration. Clear injected faults before the next normal test.

## Versuch (Deutsch)

1. LM-12 und Normalbetrieb lassen, Prüfung starten. Erwartet: OK bei 12 V, 0,350 A und 1000 lx.
2. Entnehmen, neues Modul einlegen, LED zu dunkel wählen und starten. Erwartet: NOK LUX_LOW bei 480 lx, Mindestwert 800 lx. In Ausschussbox drücken.
3. Ergebnisse zeigt beide Prüfungen. CSV speichert die letzten 100 Einträge.
4. Service braucht die PIN (Demo-PIN 1200 oder Umgebungsvariable LICHTTEST_PIN): Handbetrieb, Fehlersimulation, Kalibrierung. Fehler vor der nächsten normalen Prüfung löschen.

## Limits

The server accepts requests only for 127.0.0.1 with a matching Origin, checks every command against the station state and answers bad input with 400. The PIN is a guard against wrong clicks, not access control. The scan is a nominal 10 ms on a desktop, with no real-time guarantee and no safety function. The station pictures are static renders.

## Tests

From the repo root:

```shell
python -B -m unittest discover -s sim
python -B -m unittest discover -s hmi
```
