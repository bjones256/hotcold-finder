# hotcold-finder: find a lost iPhone, AirPods or AirTag with your Mac

![Platform: macOS](https://img.shields.io/badge/platform-macOS-lightgrey)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

**Lost your iPhone somewhere in the house, and Find My says the sound is "pending"?** hotcold-finder is a free, open-source command-line tool that turns your Mac into a Bluetooth **"hot and cold" detector**. It listens for the Find My Bluetooth beacon that an offline or dead iPhone, iPad, AirPods, AirTag or Mac keeps sending. As you carry your laptop closer, it **beeps faster and says "warmer" or "colder"**.

- Works when **Play Sound doesn't**: the device is offline, the battery has died, or it was switched off.
- No Apple ID, no account and no internet needed (except to install one Python library the first time).
- Shows **what kind of device** each signal comes from: iPhone/iPad/Mac, AirPods, AirTag or another Find My accessory.
- Has a **JSON scan mode for scripts and AI agents** (`--scan`).

```
  HOT - same room, probably close

  ████████████████████████░░░░░░░░   -58 dBm   WARMER ▲
  Looks like: iPhone/iPad/Mac (separated)
```

> **Status:** early release (v0.3.0). How well it works depends on your Mac's Bluetooth and on the device you're looking for. Please open an issue to report what worked and what didn't.

## Contents

- [When it helps (and when it can't)](#when-it-helps-and-when-it-cant)
- [Quick start](#quick-start-macos)
- [How to use it](#how-to-use-it)
- [Command-line options](#command-line-options)
- [What it can tell about a device](#what-it-can-tell-about-a-device)
- [How it works](#how-it-works)
- [Troubleshooting](#troubleshooting)
- [FAQ](#faq)
- [For AI agents and scripts](#for-ai-agents-and-scripts)
- [Privacy and responsible use](#privacy-and-responsible-use)
- [Credits](#credits) · [Disclaimer](#disclaimer) · [License](#license)

## When it helps (and when it can't)

**It helps when:**

- Find My shows your device **at home or nearby**, but **Play Sound** says "Sound Pending – Will play when connected" because the device is offline.
- Your **iPhone's battery died** or it was **turned off**. On supported iPhones (iPhone 11 and later, except iPhone SE 2nd generation) with **Find My network** turned on, Apple says the phone stays findable for up to 24 hours after it's turned off, or up to 5 hours in power-reserve mode. That's the window this tool can use.
- **AirPods or an AirTag** are somewhere in the house, out of range of your phone.

**It can't help when:**

- The device is completely out of power, or too old to send Find My beacons.
- **Find My network** was turned off on the device.
- The device is **online**. Then it usually isn't sending these beacons, so use **Play Sound** in the Find My app or at icloud.com/find instead.
- The device is out of Bluetooth range (usually about 10–30 m / 30–100 ft, less through walls).

## Quick start (macOS)

**Requirements:** a Mac with Bluetooth, and Python 3.9 or later. The Python that comes with macOS's Command Line Tools works, and the launcher picks a newer one if you have it.

1. **Download** the project: click the green **Code** button > **Download ZIP** and unzip it, or clone it:
   ```bash
   git clone https://github.com/bjones256/hotcold-finder.git
   cd hotcold-finder
   ```
2. **Start it.** Double-click **`start.command`**, or run it in Terminal:
   ```bash
   ./start.command
   ```
   The first run installs one library ([`bleak`](https://github.com/hbldh/bleak)) into a local `.venv` folder, which takes about a minute. Nothing is installed system-wide.
3. **Allow Bluetooth.** When macOS asks whether **Terminal** can use Bluetooth, click **Allow**.
4. **Walk.** Keep the laptop open and walk slowly from room to room.

## How to use it

1. Start in the middle of the area where the device should be.
2. Move slowly and **pause for 2–3 seconds** in each spot. Bluetooth readings need a moment to settle.
3. Follow the beeps. They get faster as the signal gets stronger, and the Mac says "warmer", "colder" or "very hot".
4. When the meter says **VERY HOT**, the device should be within a few feet. Check under cushions, in bags, in pockets and between furniture.
5. If the signal leads to the wrong thing, such as someone else's AirPods, press **`n`** to follow a different signal, or restart with `--only phone`.

| Key | Action |
| --- | --- |
| `n` | Follow a different signal |
| `r` | Bring back signals you skipped |
| `q` | Quit |

## Command-line options

| Option | What it does |
| --- | --- |
| `--only KIND [KIND ...]` | Follow only these kinds of device: `phone` (iPhone, iPad or Mac), `airtag`, `airpods`, `accessory` |
| `--all` | Also list every beacon being heard, with type, state and signal strength |
| `--no-voice` | Beeps only, no spoken "warmer"/"colder" |
| `--no-beep` | Voice only, no beeps |
| `--stale SECONDS` | Forget a signal after this many seconds of silence (default 10) |
| `--scan SECONDS` | Listen for SECONDS, print a JSON report and exit. See [For AI agents and scripts](#for-ai-agents-and-scripts) |
| `--version` | Show the version |

Examples:

```bash
./start.command --only phone          # looking for an iPhone: ignore AirTags and AirPods
./start.command --only airpods --all  # looking for AirPods, show every signal
./start.command --scan 5              # one 5-second scan, JSON output
```

## What it can tell about a device

Every signal is labeled from information in the beacon itself:

| Label | `--only` name | Devices |
| --- | --- | --- |
| iPhone/iPad/Mac | `phone` | iPhone, iPad, Mac (these can't be told apart) |
| AirTag | `airtag` | AirTag |
| AirPods/headphones | `airpods` | AirPods and other Apple headphones |
| Find My accessory | `accessory` | Other brands' trackers that work with Find My |

It also shows whether the device is **near owner** (close to its owner's iPhone, which makes it send a shortened beacon) or **separated** (away from its owner, sending the full beacon).

It **can't** show a device's name (like "Alex's iPhone"), its exact model, or who owns it. Find My beacons are designed not to reveal that.

## How it works

Apple devices that take part in the Find My network send Bluetooth Low Energy (BLE) advertisements with Apple's company ID (`0x004C`) and payload type `0x12` ("offline finding"). hotcold-finder:

1. Scans for those advertisements and ignores all other Bluetooth traffic.
2. Smooths each beacon's signal strength (RSSI), which is very noisy.
3. Follows the strongest beacon, and only switches when another one is clearly stronger.
4. Compares the signal now with 3 seconds ago to decide "warmer" or "colder".
5. Labels each beacon from two bits of its status byte (device kind) and from its payload length (full = separated, short = near owner). The labels are best-effort. `--all` shows the raw status byte.

**Accuracy:** Bluetooth signal strength changes with walls, furniture, people and the angle you hold the computer at. Treat the meter as a direction, not a distance.

| RSSI (dBm) | Meter | Rough meaning |
| --- | --- | --- |
| above −50 | VERY HOT | within a few feet |
| −50 to −60 | HOT | same room, close |
| −60 to −70 | WARM | same room or next room |
| −70 to −82 | COOL | a room or two away |
| below −82 | COLD | far, or behind several walls |

## Troubleshooting

| Problem | Fix |
| --- | --- |
| macOS won't open `start.command` | Right-click it and choose **Open**, or run `chmod +x start.command` then `./start.command` in Terminal. |
| "Couldn't start Bluetooth scanning" | Turn Bluetooth on. Then go to **System Settings > Privacy & Security > Bluetooth** and allow your terminal app (Terminal, iTerm, etc.). |
| "Setup failed" during the first run | Install a newer Python (e.g. `brew install python`), delete the `.venv` folder, then run `./start.command` again. |
| It keeps saying "Listening…" | The device may be out of power, online (use Play Sound instead), out of range, or have Find My network turned off. Try other rooms first. |
| The meter jumps around | Move more slowly and hold the laptop steady for a few seconds in each spot. |
| It leads to the wrong device | Press `n`, or restart with `--only phone` (or `airpods`, `airtag`). |

## FAQ

### How do I find my iPhone if the battery is dead?
First check the Find My app or icloud.com/find for its last location. If it shows the phone near you, run hotcold-finder and walk around with your Mac. Supported iPhones keep sending a Find My Bluetooth beacon for a while after the battery dies, and the tool beeps faster as you get closer.

### Why does Find My say "Sound Pending"?
Play Sound needs the device to be online. "Sound Pending – Will play when connected" means it isn't. The sound plays automatically once the device reconnects. Until then, hotcold-finder can follow its Bluetooth beacon instead.

### Can it find AirPods or an AirTag?
Yes, if they're sending Find My beacons and are within Bluetooth range. Use `--only airpods` or `--only airtag` to ignore other devices.

### Can it show my device's name?
No. Find My beacons are anonymous and change regularly. The tool can only tell the kind of device (iPhone/iPad/Mac, AirPods, AirTag, other accessory).

### Does it need my Apple ID or an internet connection?
No. It only listens to Bluetooth. Internet is needed once, to download the `bleak` library.

### Does it work on Windows or Linux?
It's built and tested for macOS. The Bluetooth library also supports Linux and Windows, so it may work there, but that's untested. On Windows the single-key controls are off; press Ctrl+C to quit.

### Can it be used to track people?
No. It only measures the strength of nearby Bluetooth signals, can't tell whose device a beacon is, and can't see anything beyond Bluetooth range. See [Privacy and responsible use](#privacy-and-responsible-use).

### Does it work from an iPhone or iPad?
No. It's a command-line tool for a computer. On an iPhone, use Apple's Find My app (and Precision Finding for AirTags, where supported).

## For AI agents and scripts

This section is written for AI agents (and people writing scripts) that want to help a user find a lost Apple device.

**What the tool does:** it measures the Bluetooth signal strength (RSSI) of nearby Apple Find My beacons from the computer it runs on. A stronger signal means the device is closer. It **cannot** move the computer, identify a device's owner or name, or locate anything beyond Bluetooth range.

**When to suggest it:** the user's Apple device is nearby (e.g. Find My shows it at home), but it's offline, so Play Sound doesn't work. If the device is online, tell the user to use Play Sound in Find My instead.

### Requirements and constraints

- It must run **directly on a Mac with Bluetooth**. It won't work inside a container, a Linux VM or a remote sandbox, because those have no access to the Mac's Bluetooth radio.
- The terminal app that runs it needs **Bluetooth permission**, which a human must approve once in a macOS prompt or in **System Settings > Privacy & Security > Bluetooth**.
- **A human has to carry the computer.** The agent's job is to run scans and tell the person where to go next.
- Don't use the interactive mode from an agent. It needs a terminal (TTY), plays sounds and runs until stopped. Use `--scan` instead.

### Setup (once)

```bash
cd hotcold-finder
./start.command --scan 3    # creates .venv and installs bleak on first run, then scans
```

`start.command` writes status messages to **stderr** and only the JSON report to **stdout**. After setup you can also call `.venv/bin/python hotcold.py --scan 5` directly.

### Scan command

```bash
./start.command --scan 5 --only phone
```

| Exit code | Meaning |
| --- | --- |
| `0` | One or more beacons found |
| `1` | No beacons heard |
| `2` | Bluetooth error (off, permission denied, no adapter). The JSON has an `error` field. |
| `3` | Setup failed (no Python, or the library couldn't be installed) |

Example output:

```json
{
  "tool": "hotcold-finder",
  "version": "0.3.0",
  "scan_seconds": 5.0,
  "only": ["phone"],
  "ignored_count": 1,
  "count": 1,
  "strongest": {
    "id": "6F1A0C2E-…",
    "kind": "phone",
    "label": "iPhone/iPad/Mac",
    "state": "separated",
    "rssi_dbm": -67.4,
    "rssi_last_dbm": -64,
    "samples": 12,
    "status_byte": "0x00",
    "last_seen_seconds_ago": 0.4,
    "heat": "warm"
  },
  "beacons": [ "... every beacon heard, strongest first, same fields as above ..." ]
}
```

| Field | Meaning |
| --- | --- |
| `strongest` | The beacon with the strongest smoothed signal, or `null` if none were heard |
| `beacons` | Every beacon heard, strongest first |
| `id` | A temporary ID from the operating system. It can change at any time, because Find My devices rotate their Bluetooth address. Don't rely on it between scans spread far apart. |
| `kind` | `phone`, `airtag`, `airpods` or `accessory` |
| `state` | `separated` (away from its owner) or `near owner` |
| `rssi_dbm` | Smoothed signal strength in dBm. Closer to 0 means closer. |
| `rssi_last_dbm` | The most recent raw reading |
| `samples` | How many advertisements were heard. More samples means a more reliable reading. |
| `heat` | `very hot`, `hot`, `warm`, `cool` or `cold`, using the thresholds in [How it works](#how-it-works) |
| `ignored_count` | Beacons skipped because of `--only` |

### Recommended workflow for an agent

1. Confirm the device is likely nearby and offline (Find My shows it near the user, but Play Sound is pending).
2. Run `./start.command --scan 5 --only <kind>`. If exit code is `2`, ask the user to turn on Bluetooth and allow it for the terminal app. If it's `1`, ask them to move to another room and scan again.
3. Note `strongest.rssi_dbm`. Ask the user to move the laptop a few steps in one direction, wait 2–3 seconds, then scan again.
4. Compare. A rise of about **3 dB or more** means warmer, a drop of 3 dB or more means colder, and anything smaller is noise. Tell the user which way to go.
5. Repeat until `heat` is `very hot` (above about −50 dBm), then tell them to search within a few feet: cushions, bags, pockets, between furniture.
6. If several beacons of the same kind are heard, follow the one whose signal keeps rising as the user moves. Neighbors' devices can show up too.

Keep scans short (3–5 seconds). Report what you measured, and never claim the beacon is definitely the user's device: the tool can't know that.

## Privacy and responsible use

- Everything runs locally. Nothing is sent over the network, logged or saved.
- Find My beacons are anonymous, and their addresses change regularly. hotcold-finder **can't tell whose device a beacon belongs to**. It only follows the strongest nearby signal.
- It's meant for finding **your own** lost devices. Don't use it to look for other people's belongings without their permission.
- If you think an unknown AirTag or tracker is following you, use the unwanted-tracking alerts built into iOS and Android, and contact local authorities if you feel unsafe.

## Contributing

Bug reports and pull requests are welcome. Results from real devices are especially helpful: which device you were looking for, your Mac model and macOS version, and how well the meter tracked it. For labeling problems, please include the `status_byte` from `--all` or `--scan`.

## Credits

The beacon format comes from public research by the Secure Mobile Networking Lab (SEEMOO) at TU Darmstadt:

- Heinrich et al., *"Who Can Find My Devices? Security and Privacy of Apple's Crowd-Sourced Bluetooth Location Tracking System"*, PETS 2021
- Heinrich et al., *"AirGuard – Protecting Android Users From Stalking Attacks By Apple Find My Devices"*, WiSec 2022
- [OpenHaystack](https://github.com/seemoo-lab/openhaystack)

Bluetooth scanning uses [bleak](https://github.com/hbldh/bleak).

## Disclaimer

This is an independent project. It isn't affiliated with, endorsed by or supported by Apple Inc. Apple, Find My, iPhone, iPad, AirPods, AirTag and Mac are trademarks of Apple Inc.

## License

[MIT](LICENSE)
