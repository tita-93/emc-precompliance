# emc-precompliance (emcprecheck)

**Check your EMC pre-scans against CISPR 32 / EN 55032 and FCC Part 15 limits in one command.**
Load a spectrum analyzer trace, add your LISN, antenna and cable factors, and get margins, the worst peaks to re-measure and a clear **PASS / MARGINAL / FAIL** verdict, with plots and HTML/Excel reports.

Made for hardware engineers who want to know *before* booking the EMC lab whether the product will pass.

![python](https://img.shields.io/badge/python-3.10%2B-blue)
![license](https://img.shields.io/badge/license-MIT-green)

![GUI](docs/images/gui_conducted_plot.png)

## Three ways to use it

| You are... | Use |
|---|---|
| Not a programmer | **Windows app:** download `EMC-Precheck.exe` from [Releases](https://github.com/tita-93/emc-precompliance/releases), double-click, done |
| Comfortable with Python | **GUI:** `emcprecheck-gui`, or **command line:** `emcprecheck analyze ...` |
| Automating | Python API or command line in scripts and CI |

## The GUI

1. **Scan file:** Browse to the CSV exported from your spectrum analyzer, or press **Conducted** / **Radiated** to load a demo.
2. **Standard:** pick from the list, e.g. *EN 55032 / CISPR 32 Class B, conducted (QP + AV)*, *Class B radiated 3 m*, *FCC Part 15 Class B*, or *My own limit line (CSV)*.
3. **Correction factors:** add your LISN, antenna factor and cable loss files with **Add file...**.
4. **Settings:** scan detector (PK, QP, AV), safety margin, report title. Press **Run check**.

You get a PASS / MARGINAL / FAIL banner with the worst margin, the plot, a summary per limit, the worst peaks to re-measure, and buttons to open the HTML report.

![Worst peaks](docs/images/gui_radiated_peaks.png)

## Features

* **Built-in limit lines:** CISPR 32 / EN 55032 Class A and B (conducted QP and AV, radiated 3 m and 10 m, 1 to 6 GHz) and FCC Part 15 Class B radiated. Sloped limits use log-frequency interpolation, as defined in the standard.
* **Your own limits** from a simple CSV (product standards, internal targets).
* **Transducer factors:** LISN, antenna factor, cable loss, attenuators, preamp gain. Any number of CSV tables, interpolated and added automatically.
* **Pre-compliance safety margin** (default 6 dB): MARGINAL warns you when a result is too close to the limit to trust a pre-scan.
* **Worst peak list**: the frequencies to re-measure with the real QP or AV detector.
* **Scan import** from any analyzer CSV: Hz, kHz, MHz or GHz, dBµV or dBm (converted for 50 Ω).
* **Optional capture** straight from a spectrum analyzer over VISA (Keysight, Rohde & Schwarz, Rigol style SCPI).
* **Reports:** PNG plot, self-contained HTML, Excel (Summary, Peaks, Scan) and CSV.

## Install

**No Python:** download `EMC-Precheck.exe` from the [Releases](https://github.com/tita-93/emc-precompliance/releases) page (Windows). Blocked by Windows? See [Windows app: if it is blocked](#windows-app-if-it-is-blocked).

**With Python 3.10+:**

```bash
pip install "emcprecheck[full] @ git+https://github.com/tita-93/emc-precompliance.git"
emcprecheck-gui       # open the window
# add [capture] to read traces from an analyzer over VISA
```

On Linux, the GUI also needs `sudo apt install python3-tk`.

## Try it in 10 seconds

```bash
emcprecheck demo
```

It runs two realistic synthetic examples, a conducted scan of a 400 kHz buck converter and a radiated scan of a 25 MHz clock board, and writes the reports to `emc_report_demo/`.

## Use it on your scan

```bash
# Conducted, mains port, Class B (QP + AV limits), with the LISN factor
emcprecheck analyze examples/conducted_scan.csv --limits conducted-b --factors examples/lisn_factor.csv

# Radiated at 3 m, raw receiver reading + antenna factor + cable loss
emcprecheck analyze examples/radiated_scan_raw.csv --limits radiated-b-3m \
    --factors examples/antenna_factor.csv examples/cable_loss.csv --margin 6

# Your own limit line
emcprecheck analyze scan.csv --limits examples/my_limit.csv

# List all built-in limits and presets
emcprecheck limits
```

Exit code: `0` = PASS, `1` = MARGINAL or FAIL, so it also works in scripts and CI.

## Example output

### Conducted emissions plot

![Conducted demo](docs/images/conducted_demo.png)

### Conducted emissions (terminal)
```
CISPR 32 Class B conducted QP   worst margin +2.1 dB at 0.400 MHz   MARGINAL
CISPR 32 Class B conducted AV   worst margin -7.9 dB at 0.400 MHz   FAIL
OVERALL FAIL
```
Reading it: the 400 kHz fundamental passes QP, but only by 2.1 dB (under the 6 dB safety margin), and the **peak** reading is 7.9 dB over the **average** limit. Next step: re-measure 0.4 and 0.8 MHz with the AV detector before redesigning the input filter.

### Radiated emissions at 3 m
The 6th harmonic of the 25 MHz clock (150 MHz) is boosted by a cable resonance and fails by 6.9 dB. 50 MHz sits right on the limit.

![Radiated demo](docs/images/radiated_demo.png)

### HTML report
One page with the verdict, plot, summary per limit and the worst peaks, colour-coded.

![HTML report](docs/images/html_report.png)

### Files written

| File | Content |
|---|---|
| `<name>.html` | Self-contained report, easy to share or archive |
| `<name>.png` | Plot: scan, limits, safety margin (dashed), peak markers with margins |
| `<name>.xlsx` | Sheets: Summary, Peaks, Scan |
| `<name>_summary.csv` | Worst margin and verdict per limit |
| `<name>_peaks.csv` | Worst peaks per limit |

## Input formats

**Scan CSV:** frequency + level. The header sets the unit.

```
freq_mhz,level_dbuv          or     Freq_Hz,Level_dBm
0.150000,27.31                      150000,-79.7
```

**Factor CSV:** frequency + dB, added to the reading. Use negative values for preamp gain.

```
freq_mhz,af_db_per_m
30,18
100,10
1000,22
```

Field strength (dBµV/m) = reading (dBµV) + antenna factor (dB/m) + cable loss (dB)

**Custom limit CSV:** points joined in log-frequency.

```
freq_mhz,limit_dbuv
0.15,70
0.5,60
30,60
```

## Built-in limits

| Preset | Lines | Range |
|---|---|---|
| `conducted-b` | CISPR 32 Class B QP 66 to 56 / 56 / 60 dBµV, AV 56 to 46 / 46 / 50 dBµV | 0.15 to 30 MHz |
| `conducted-a` | CISPR 32 Class A QP 79 / 73 dBµV, AV 66 / 60 dBµV | 0.15 to 30 MHz |
| `radiated-b-10m` | CISPR 32 Class B QP 30 / 37 dBµV/m | 30 MHz to 1 GHz |
| `radiated-b-3m` | CISPR 32 Class B QP 40 / 47 dBµV/m | 30 MHz to 1 GHz |
| `radiated-a-10m` / `radiated-a-3m` | CISPR 32 Class A QP 40 / 47 and 50 / 57 dBµV/m | 30 MHz to 1 GHz |
| `radiated-b-1g` | CISPR 32 Class B 3 m AV 50 / 54, PK 70 / 74 dBµV/m | 1 to 6 GHz |
| `fcc-b-3m` | FCC Part 15 Class B QP 40 / 43.5 / 46 / 54 dBµV/m | 30 MHz to 1 GHz |

## Capture from an analyzer

```python
from emcprecheck.capture import capture, save_scan

RESOURCE = "TCPIP0::192.168.1.70::inst0::INSTR"          # Ethernet
# RESOURCE = "USB0::0x2A8D::0x0D0B::MY12345678::INSTR"   # USB

f, l = capture(RESOURCE, start_hz=150e3, stop_hz=30e6, rbw_hz=9e3, points=4001, detector="POS")
save_scan("my_scan.csv", f, l)
```

Use RBW 9 kHz for 150 kHz to 30 MHz and 120 kHz for 30 MHz to 1 GHz (CISPR 16 bandwidths). The SCPI commands sit in one dictionary (`capture.SCPI`) so you can adapt them to your analyzer. Full example: `examples/capture_and_check.py`.

## Good to know

* **Peak vs QP/AV:** a peak scan is always ≥ quasi-peak ≥ average. If peak passes, you pass. If it fails, re-measure the listed peaks with the correct detector.
* **Safety margin:** pre-scan setups (no chamber, near-field, cheaper LISN) are less accurate than an accredited lab. 6 dB is a common rule of thumb.
* **Not a certification.** Always check the current edition of the standard (and any product family standard) for your product.

## Windows app: if it is blocked

The app is new and not code-signed yet, so Windows and browsers may warn about it. Check the checksum first (see Security below), then:

**1. The browser blocks the download** ("not commonly downloaded" or "could harm your device")
* Edge: click **...** next to the download, then **Keep**, **Show more**, **Keep anyway**.
* Chrome: open Downloads (Ctrl+J) and click **Keep**.

**2. A blue window appears when you open it** ("Windows protected your PC")
* Click **More info**, then **Run anyway**.

**3. Windows Security deletes it** ("Threat found")
* This is a false positive that is common for apps built with Python.
* Open **Windows Security > Virus & threat protection > Protection history**, choose the item, then **Actions > Allow on device**.

Only allow the app if the checksum matches the `.sha256` file. On a work or school computer, IT may block unknown apps completely: use a personal computer or the Python install instead.

The first start can take 10 to 20 seconds while the app unpacks.

## Security

* Runs fully on your computer: no accounts, no telemetry, nothing uploaded.
* Exported CSV and Excel files are protected against formula injection.
* Dependabot and CodeQL check the code and its libraries automatically.
* Each Windows download comes with a `.sha256` file. Check it before running:

```
certutil -hashfile EMC-Precheck.exe SHA256
```

The printed value must match the `.sha256` file.

Found a security problem? See [SECURITY.md](SECURITY.md).

## License

MIT. Made by [tita-93](https://github.com/tita-93). Not affiliated with CISPR, IEC, CENELEC or the FCC.
