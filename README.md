# CECRemote
Basic python "virtual remote" to control a TV over a libCEC enabled adapter

![CEC Virtual Remote](screenshot.png)

---

## Prerequisites

- **Pulse-Eight USB-CEC Adapter** (or compatible libCEC device)  
  Install the official software from [pulse-eight.com](https://www.pulse-eight.com/p/104/usb-hdmi-cec-adapter).  
  The installer provides `cec-client.exe`, expected at:  
  `C:\Program Files (x86)\Pulse-Eight\USB-CEC Adapter\cec-client.exe`

- **Python 3** with `tkinter` (included in the standard library on Windows)

> **Note:** The Pulse-Eight Python bindings (`_cec.pyd`) bundled with the adapter software are Python 2.7 only and cannot be used with Python 3. This app uses `cec-client.exe` via subprocess instead.

---

## Usage

```
python virtual_remote.py
```

The app auto-detects the adapter on startup. The status indicator in the top-left turns green when the adapter is ready. Use **Reconnect** if the adapter is unplugged and reconnected.

### Controls

| Section | Button | Action |
|---|---|---|
| Power | **Power On** | Broadcasts `ActiveSource` — wakes the TV and announces the adapter's presence |
| Power | **Standby** | Sends `standby` to all CEC devices on the bus |
| Volume | **Vol +** / **Vol −** | Sends volume up / down to the audio system |
| Volume | **Mute** | Toggles mute on the audio system |
| HDMI Input | Dropdown | Select the target HDMI port by physical address |
| HDMI Input | **Switch to this input** | Switches the TV to the selected HDMI port |
| | **Scan Devices** | Scans the CEC bus and logs detected devices |

### Switching HDMI inputs

Select the target port from the **HDMI Input** dropdown (physical addresses map as HDMI N → `N.0.0.0`), then press **Switch to this input**. The app sends a raw `ActiveSource` CEC frame directly without changing its own registered physical address.

---

## Known Issues

### Other CEC devices may briefly steal the input

If another CEC-capable device (e.g. Apple TV, game console) is powered on and asserts `ActiveSource` within a few seconds of a switch command, the TV will follow it and change inputs. This is standard CEC bus behaviour — any device on the bus can claim active-source status at any time.

As a workaround, press **Switch to this input** again once the competing device has finished its startup sequence. A future release will include an automated retry mode that re-sends the switch command every few seconds for ~30 seconds.

### `pa` (physical address) command causes input bounce on LG SIMPLINK

Sending `pa NNNN` in cec-client triggers a `ReportPhysicalAddress` broadcast. LG SIMPLINK TVs interpret this as a device moving ports and auto-switch to the reported address, causing the TV to bounce back to the previously active input. The app avoids this by sending a raw `tx 1F:82:HH:LL` frame instead.

### Adapter shows as "CECTESTER" in the TV's input list

cec-client identifies itself as a recording device at physical address `1.0.0.0` regardless of which HDMI port the adapter is physically plugged into. This label is cosmetic and does not affect function.
