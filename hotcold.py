#!/usr/bin/env python3
"""
hotcold-finder: track down a lost Apple device by "hot and cold".

When an iPhone, iPad, Mac, AirPods or AirTag has no internet connection (and,
on newer iPhones, for a while after the battery dies or the phone is switched
off), it keeps sending a small Bluetooth Low Energy beacon for Apple's Find My
network. This script listens for those beacons and beeps faster as you carry
your computer closer to the strongest one.

It cannot tell whose device a beacon belongs to: the beacons are anonymous and
their addresses rotate. It only follows signal strength.

Keys while running:  n = follow a different signal   r = reset   q = quit
Scripts and AI agents: use --scan SECONDS for a one-shot JSON report.
"""
import argparse
import asyncio
import collections
import json
import os
import shutil
import subprocess
import sys
import time

try:
    import termios
    import tty
except ImportError:  # Windows: no single-key controls, Ctrl+C still quits
    termios = tty = None

try:
    from bleak import BleakScanner
except ImportError:
    sys.exit("Missing dependency 'bleak'. Use ./start.command on macOS, or run: pip install bleak")

__version__ = "0.3.0"

APPLE_COMPANY_ID = 0x004C     # Apple's Bluetooth SIG company identifier
OFFLINE_FINDING_TYPE = 0x12   # first byte of an Apple Find My ("offline finding") payload
MAC_BEEP_SOUND = "/System/Library/Sounds/Tink.aiff"
WEAK_DBM, STRONG_DBM = -100, -40   # signal range shown on the meter

# Two bits of the beacon's status byte say what kind of device sent it
# (see Heinrich et al., "AirGuard", 2022). This is a best-effort label.
DEVICE_TYPE_MASK, DEVICE_TYPE_SHIFT = 0x30, 4
DEVICE_TYPES = {
    0: ("phone", "iPhone/iPad/Mac"),
    1: ("airtag", "AirTag"),
    2: ("accessory", "Find My accessory"),
    3: ("airpods", "AirPods/headphones"),
}
KIND_CHOICES = [key for key, _ in DEVICE_TYPES.values()]
FULL_PAYLOAD_LENGTH = 0x19    # devices away from their owner send the full 25-byte payload


def describe_beacon(data):
    """Return (kind, label, state, status_byte) for an offline-finding payload."""
    status = data[2] if len(data) > 2 else 0
    kind, label = DEVICE_TYPES[(status & DEVICE_TYPE_MASK) >> DEVICE_TYPE_SHIFT]
    separated = len(data) > 1 and data[1] >= FULL_PAYLOAD_LENGTH
    return kind, label, ("separated" if separated else "near owner"), status


def clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def find_speech_command():
    """Return a command prefix that speaks text aloud, or None."""
    for cmd in (["say"], ["spd-say"], ["espeak"]):
        if shutil.which(cmd[0]):
            return cmd
    return None


def heat_word(rssi):
    if rssi > -50:
        return "VERY HOT - it should be within a few feet"
    if rssi > -60:
        return "HOT - same room, probably close"
    if rssi > -70:
        return "WARM"
    if rssi > -82:
        return "COOL"
    return "COLD - weak signal, try another room"


def meter(rssi, width=32):
    n = round(clamp((rssi - WEAK_DBM) / (STRONG_DBM - WEAK_DBM)) * width)
    return "█" * n + "░" * (width - n)


class Finder:
    def __init__(self, beep=True, voice=True, stale=10.0, show_all=False, only=None):
        self.stale = stale
        self.show_all = show_all
        self.only = set(only) if only else None
        self.ignored = {}   # id -> last time heard, for beacons filtered out by --only
        self.speech = find_speech_command() if voice else None
        self.beep = beep
        self.beep_cmd = (["afplay", MAC_BEEP_SOUND]
                         if beep and shutil.which("afplay") and os.path.exists(MAC_BEEP_SOUND)
                         else None)
        self.signals = {}   # id -> {"ema": float, "last": t, "hist": deque[(t, ema)]}
        self.skipped = set()
        self.target = None
        self.started = time.time()
        self.stop_event = None
        self.keys_enabled = False

    # ---- Bluetooth -------------------------------------------------------

    def on_advertisement(self, device, adv):
        data = adv.manufacturer_data.get(APPLE_COMPANY_ID)
        if not data or data[0] != OFFLINE_FINDING_TYPE:
            return
        rssi = getattr(adv, "rssi", None)
        if rssi is None:
            rssi = getattr(device, "rssi", None)
        if rssi is None:
            return
        now = time.time()
        kind, label, state, status = describe_beacon(data)
        if self.only and kind not in self.only:
            self.ignored[device.address] = now
            return
        s = self.signals.get(device.address)
        if s is None:
            s = {"ema": float(rssi), "last": now, "hist": collections.deque(), "n": 0}
            self.signals[device.address] = s
        else:
            s["ema"] = 0.7 * s["ema"] + 0.3 * rssi   # smooth out jumpy readings
            s["last"] = now
        s["n"] += 1
        s.update(kind=kind, label=label, state=state, status=status, rssi=rssi)
        s["hist"].append((now, s["ema"]))
        while s["hist"] and now - s["hist"][0][0] > 15:
            s["hist"].popleft()

    # ---- Signal tracking -------------------------------------------------

    def live(self):
        now = time.time()
        return {k: v for k, v in self.signals.items()
                if now - v["last"] < self.stale and k not in self.skipped}

    def pick_target(self):
        """Follow the strongest signal, without hopping between similar ones."""
        cur = self.live()
        if not cur:
            self.target = None
            return None
        best = max(cur, key=lambda k: cur[k]["ema"])
        if self.target not in cur or cur[best]["ema"] > cur[self.target]["ema"] + 10:
            self.target = best
        return self.target

    @staticmethod
    def trend(s):
        """Change in smoothed signal strength over roughly the last 3 seconds (dB)."""
        now = time.time()
        older = [e for t, e in s["hist"] if now - t >= 3.0]
        if not older:
            return 0.0
        return s["ema"] - older[-1]

    # ---- Output ----------------------------------------------------------

    def say(self, text):
        if self.speech:
            subprocess.Popen(self.speech + [text],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def render(self):
        now = time.time()
        t = self.pick_target()
        lines = ["", f"  hotcold-finder {__version__}", "  " + "=" * 22, ""]
        word = None
        if t is None:
            lines.append("  Listening for Find My Bluetooth beacons...")
            if now - self.started > 25:
                lines += ["",
                          "  Nothing heard yet. Carry the computer slowly into other rooms.",
                          "  If nothing shows up anywhere, the device may be fully out of",
                          "  power, or it may be online (then use Play Sound in Find My)."]
        else:
            s = self.signals[t]
            r = s["ema"]
            d = self.trend(s)
            arrow = "WARMER ▲" if d >= 3 else ("COLDER ▼" if d <= -3 else "steady")
            lines += [f"  {heat_word(r)}", "",
                      f"  {meter(r)}  {r:4.0f} dBm   {arrow}",
                      f"  Looks like: {s['label']} ({s['state']})", ""]
            others = len(self.live()) - 1
            if others > 0:
                lines.append(f"  {others} other Find My signal(s) nearby. If this one leads")
                lines.append("  to the wrong thing, press n (or use --only, e.g. --only phone).")
            if self.skipped:
                lines.append(f"  Skipped signals: {len(self.skipped)}  (press r to bring them back)")
            word = "warmer" if d >= 3 else ("colder" if d <= -3 else None)
            if r > -50:
                word = "very hot"

        if self.only:
            n_ignored = sum(1 for v in self.ignored.values() if now - v < self.stale)
            lines += ["", f"  Following only: {', '.join(sorted(self.only))}"
                      + (f"   (ignoring {n_ignored} other signal(s))" if n_ignored else "")]

        if self.show_all:
            cur = self.live()
            lines += ["", "  All Find My signals heard in the last few seconds:"]
            for k in sorted(cur, key=lambda k: -cur[k]["ema"])[:8]:
                v = cur[k]
                mark = ">" if k == t else " "
                lines.append(f"   {mark} {v['ema']:5.0f} dBm  {v['label']:<19} {v['state']:<11}"
                             f" status 0x{v['status']:02x}  seen {now - v['last']:4.1f}s ago")

        lines += ["",
                  "  Tips: keep the computer open, move slowly and pause 2-3 seconds",
                  "  in each spot. Beeps get faster as the signal gets stronger."]
        lines.append("  Keys: n = try a different signal   r = reset   q = quit"
                     if self.keys_enabled else "  Press Ctrl+C to quit.")
        sys.stdout.write("\033[H\033[J" + "\n".join(lines) + "\n")
        sys.stdout.flush()
        return word

    async def display_loop(self):
        last_word, last_spoken = None, 0.0
        while True:
            word = self.render()
            now = time.time()
            if word and now - last_spoken > 4 and (word != last_word or now - last_spoken > 9):
                self.say(word)
                last_word, last_spoken = word, now
            await asyncio.sleep(0.5)

    async def beep_loop(self):
        while True:
            s = self.signals.get(self.target) if self.target else None
            if not self.beep or s is None or time.time() - s["last"] > self.stale:
                await asyncio.sleep(0.5)
                continue
            if self.beep_cmd:
                subprocess.Popen(self.beep_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                sys.stdout.write("\a")
                sys.stdout.flush()
            frac = clamp((s["ema"] - WEAK_DBM) / (STRONG_DBM - WEAK_DBM))
            await asyncio.sleep(1.6 - 1.45 * frac)   # 1.6 s apart when weak, 0.15 s when strong

    # ---- Keys and main loop ---------------------------------------------

    def on_key(self):
        ch = sys.stdin.read(1).lower()
        if ch == "q":
            self.stop_event.set()
        elif ch == "n" and self.target:
            self.skipped.add(self.target)
            self.target = None
        elif ch == "r":
            self.skipped.clear()

    def scan_report(self, seconds):
        """Machine-readable summary of every beacon heard, strongest first."""
        now = time.time()
        beacons = []
        for k, v in sorted(self.signals.items(), key=lambda kv: -kv[1]["ema"]):
            beacons.append({
                "id": k,
                "kind": v["kind"],
                "label": v["label"],
                "state": v["state"],
                "rssi_dbm": round(v["ema"], 1),
                "rssi_last_dbm": v["rssi"],
                "samples": v["n"],
                "status_byte": f"0x{v['status']:02x}",
                "last_seen_seconds_ago": round(now - v["last"], 1),
                "heat": heat_word(v["ema"]).split(" - ")[0].lower(),
            })
        return {
            "tool": "hotcold-finder",
            "version": __version__,
            "scan_seconds": seconds,
            "only": sorted(self.only) if self.only else None,
            "ignored_count": len(self.ignored),
            "count": len(beacons),
            "strongest": beacons[0] if beacons else None,
            "beacons": beacons,
        }

    async def scan(self, seconds):
        """Listen for a fixed time, then return a report (no sound, no screen)."""
        scanner = BleakScanner(detection_callback=self.on_advertisement)
        await scanner.start()
        try:
            await asyncio.sleep(seconds)
        finally:
            await scanner.stop()
        return self.scan_report(seconds)

    async def run(self):
        self.stop_event = asyncio.Event()
        scanner = BleakScanner(detection_callback=self.on_advertisement)
        try:
            await scanner.start()
        except Exception as e:  # usually Bluetooth off or permission denied
            print("\nCouldn't start Bluetooth scanning:", e)
            print("\nMake sure Bluetooth is on. On macOS, open System Settings > Privacy & Security >")
            print("Bluetooth and allow your terminal app, then start this again.")
            return
        loop = asyncio.get_running_loop()
        if self.keys_enabled:
            loop.add_reader(sys.stdin.fileno(), self.on_key)
        tasks = [asyncio.ensure_future(self.display_loop()),
                 asyncio.ensure_future(self.beep_loop())]
        try:
            await self.stop_event.wait()
        finally:
            for task in tasks:
                task.cancel()
            if self.keys_enabled:
                loop.remove_reader(sys.stdin.fileno())
            await scanner.stop()


def main():
    p = argparse.ArgumentParser(
        description="Find a lost Apple device by following its Find My Bluetooth beacon.")
    p.add_argument("--no-beep", action="store_true", help="don't beep")
    p.add_argument("--no-voice", action="store_true", help="don't say 'warmer' / 'colder'")
    p.add_argument("--all", action="store_true", help="also list every beacon being heard")
    p.add_argument("--only", nargs="+", choices=KIND_CHOICES, metavar="KIND",
                   help="follow only these kinds of device: " + ", ".join(KIND_CHOICES)
                        + " (phone = iPhone, iPad or Mac)")
    p.add_argument("--stale", type=float, default=10.0, metavar="SECONDS",
                   help="forget a signal after this many seconds of silence (default 10)")
    p.add_argument("--scan", type=float, metavar="SECONDS",
                   help="listen for SECONDS, print a JSON report and exit (for scripts and "
                        "AI agents; exit code 0 = beacons found, 1 = none, 2 = Bluetooth error)")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    args = p.parse_args()

    finder = Finder(beep=not args.no_beep, voice=not args.no_voice,
                    stale=args.stale, show_all=args.all, only=args.only)

    if args.scan is not None:
        try:
            report = asyncio.run(finder.scan(max(0.5, args.scan)))
        except Exception as e:  # Bluetooth off, permission denied, no adapter
            print(json.dumps({"tool": "hotcold-finder", "version": __version__,
                              "error": f"{type(e).__name__}: {e}"}))
            sys.exit(2)
        print(json.dumps(report, indent=2))
        sys.exit(0 if report["count"] else 1)

    use_keys = termios is not None and sys.stdin.isatty()
    old = termios.tcgetattr(sys.stdin.fileno()) if use_keys else None
    finder.keys_enabled = use_keys
    try:
        if use_keys:
            tty.setcbreak(sys.stdin.fileno())
        sys.stdout.write("\033[?25l")  # hide cursor
        asyncio.run(finder.run())
    except KeyboardInterrupt:
        pass
    finally:
        if use_keys:
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, old)
        sys.stdout.write("\033[?25h\n")
        print("Stopped.")


if __name__ == "__main__":
    main()
