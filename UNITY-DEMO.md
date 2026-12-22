# Lichttest Unity demo

A 3D twin of the test station from docs/render. It replays rows recorded from the Python model (sim/lichttest_model.py, driven through hmi/server.py). It is not connected to a Siemens PLC and drives no hardware.

## Run it

Double-click Start-Unity.cmd. The player in LocalDemo runs on its own, without Python.

1. Pick a scenario in the panel: Pass (1000 lx), Dim LED (480 lx, rejected) or E-stop (stop during the test, fault F01).
2. Pick a view above the 3D area: Station, Probe head or Reject box.
3. Use the bar at the bottom to pause, restart, slow down to 0.5x or 0.25x, or drag through the run.

The panel shows the step, faults, the three measured values against the LM-12 recipe and every PLC input and output of the row. Lamps, test power, the HMI screen and the reject slot LED show the row as it is. Clamp and pins travel in 0.4 s and 0.3 s, the stroke times of the model. The guard door and the operator's path with the module are drawn for the eye; the model only knows the switch and the part sensor.

## Live with CODESYS

Start-Live.cmd runs the same player against the CODESYS integrated simulation. That is still a desktop simulation, not a Siemens PLC. In live mode the panel says LIVE and the scene follows the PLC snapshots; between two snapshots the clamp and pins move at their real stroke times.

## Rebuild

1. Model: `blender -b --factory-startup -P unity/station_fbx.py` (Blender 5.1) writes unity/Assets/Station/Lichttest.fbx and its materials file from docs/render/station.py.
2. Data: `python -B unity/export.py` writes unity/Assets/Resources/run0.csv to run2.csv. The column names are the field names the twin reads.
3. Player: open unity in Unity 6000.3.15f1 and choose Twin > Build Windows demo. The scene and Assets/Materials are made again on every build, so change Station.cs or station_fbx.py, not the scene.

## Checks

EditMode tests (Window > General > Test Runner) compare the rows with values printed from the Python model and check that the scene shows each row.

`LocalDemo\Lichttest.exe -verifyTwin -logFile "%CD%\unity\QA\player.log"` checks three reference rows against the 3D scene and saves unity\QA\view0.png to view2.png. It ends with TWIN PASS.

`LocalDemo\Lichttest.exe -recordPreview <folder>` saves all three scenarios at real time as 30 fps PNG frames.

## Credits

Lighting uses the HDRI empty_warehouse_01 from Poly Haven (CC0), in unity/Assets/ThirdParty/PolyHaven.
