# Lichttest-S7: web replay and operator panel

Two browser views of the Python model. Neither talks to a Siemens PLC, PLCSIM or any hardware.

## web/index.html: replay

Open the file in a browser. It needs no server and loads nothing from the internet. It replays three runs that web/build.py recorded from the model: normal LM-12 cycle (OK), dim LED (NOK LUX_LOW, part into the reject box) and E-stop while the test power is on (F01, step 900, power off). German and English.

Every number, step and alarm on the page comes from the recorded frames. Commands go through hmi/server.py, so the runs obey the panel's interlocks. Step names and alarm texts come from hmi/ui.js, alarm classes from docs/05-hmi.md, addresses from docs/02-io-list.md. Clamp, pin and door travel and the drop into the reject box are drawn for the eye.

Files:

- web/build.py: runs the model, writes index.html and web/data.
- web/src: page template, drawing helpers and the station drawing.
- web/data: tag list, model trace (every 50 ms, all 25 tags), PLC source order with SHA256 (LF line ends, as in Git) and the acceptance list. The TIA columns say Pending.
- web/test_web.py: fails if the page or the CSV files differ from a fresh model run, or if the shown values break the model's rules.

From the repo root:

```shell
python -B web/build.py --check
python -B -m unittest discover -s web
python -B web/build.py
```

The last line rebuilds the page after a change to the model, hmi/ui.js, the docs or web/src.

## hmi: interactive panel

Run hmi/Start.cmd (Python on PATH). It serves the panel on http://127.0.0.1:8765/ only. See hmi/README.md. Tests from the repo root:

```shell
python -B -m unittest discover -s hmi
```

## Not done

The SCL in plc/ has not been compiled in TIA Portal. PLCSIM, WinCC and the hardware configuration are not tested. Measured results go into the TIA result column of web/data/Acceptance.csv, next to the model result.
