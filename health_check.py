#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════╗
║              🛸  DRONE HEALTH CHECK  🛸                     ║
║         WiFi Log Analyzer — Pre-Flight Diagnostics          ║
╚══════════════════════════════════════════════════════════════╝

Scans a drone wifi_log file and produces a health report:
  • GPS CRC errors
  • Geomagnetic calibration attempts
  • Average FPS & bitrate from UVC stream
  • Final READY / NOT READY verdict
"""

import re
import sys
import os
from datetime import datetime

import pandas as pd

# ─── Force UTF-8 output on Windows ──────────────────────────
if sys.stdout.encoding != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

# ─── Configuration ───────────────────────────────────────────
LOG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wifi_log")

# Regex patterns
RE_GPS_ERROR    = re.compile(r"crc languang gps is error", re.IGNORECASE)
RE_GEO_CALIB    = re.compile(r"Geomagnetic calibration", re.IGNORECASE)
RE_UVC_LINE     = re.compile(
    r"uvc\s+u32cnt=\d+,\s*fps:\s*(\d+),\s*bitrate:\s*(\d+)\s*KB/s",
    re.IGNORECASE,
)
RE_WARN_TIMEOUT = re.compile(r"\[Warn\]\s*timeout", re.IGNORECASE)


def parse_log(filepath: str) -> dict:
    """
    Read the log file and extract all relevant metrics.
    Returns a dict with raw counts and UVC sample lists.
    """
    gps_errors: list[int] = []         # line numbers
    geo_calib_lines: list[int] = []    # line numbers
    uvc_fps: list[int] = []
    uvc_bitrate: list[int] = []
    timeout_count = 0
    total_lines = 0

    with open(filepath, "r", encoding="utf-8", errors="replace") as f:
        for lineno, raw_line in enumerate(f, start=1):
            total_lines += 1
            line = raw_line.strip()

            if RE_GPS_ERROR.search(line):
                gps_errors.append(lineno)

            if RE_GEO_CALIB.search(line):
                geo_calib_lines.append(lineno)

            m = RE_UVC_LINE.search(line)
            if m:
                uvc_fps.append(int(m.group(1)))
                uvc_bitrate.append(int(m.group(2)))

            if RE_WARN_TIMEOUT.search(line):
                timeout_count += 1

    return {
        "total_lines":     total_lines,
        "gps_errors":      gps_errors,
        "geo_calib_lines": geo_calib_lines,
        "uvc_fps":         uvc_fps,
        "uvc_bitrate":     uvc_bitrate,
        "timeout_count":   timeout_count,
    }


def build_dataframe(data: dict) -> pd.DataFrame:
    """
    Build a pandas DataFrame summarising the UVC stream samples.
    """
    records = []
    for i, (fps, br) in enumerate(zip(data["uvc_fps"], data["uvc_bitrate"]), start=1):
        records.append({
            "Sample":       i,
            "FPS":          fps,
            "Bitrate_KBs":  br,
        })
    return pd.DataFrame(records)


def determine_status(gps_count: int, calib_count: int) -> str:
    """
    Decision logic:
      - Any GPS errors        → NOT READY
      - Calibration running   → NOT READY
      - Otherwise             → READY TO FLY
    """
    if gps_count > 0 or calib_count > 0:
        return "⛔  NOT READY"
    return "✅  READY TO FLY"


def print_report(data: dict, df: pd.DataFrame) -> None:
    """Pretty-print the full health-check report."""

    gps_count   = len(data["gps_errors"])
    calib_count = len(data["geo_calib_lines"])
    status      = determine_status(gps_count, calib_count)

    # Compute averages
    avg_fps     = df["FPS"].mean()         if not df.empty else 0.0
    avg_bitrate = df["Bitrate_KBs"].mean() if not df.empty else 0.0
    min_fps     = df["FPS"].min()          if not df.empty else 0
    max_fps     = df["FPS"].max()          if not df.empty else 0
    min_br      = df["Bitrate_KBs"].min()  if not df.empty else 0
    max_br      = df["Bitrate_KBs"].max()  if not df.empty else 0

    W = 62  # box width

    print()
    print("╔" + "═" * W + "╗")
    print("║" + "  🛸  DRONE HEALTH CHECK REPORT  🛸  ".center(W) + "║")
    print("╠" + "═" * W + "╣")
    print("║" + f"  Logfil:  {os.path.basename(LOG_FILE)}".ljust(W) + "║")
    print("║" + f"  Linjer scannet:  {data['total_lines']}".ljust(W) + "║")
    print("║" + f"  Tidspunkt:  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}".ljust(W) + "║")
    print("╠" + "═" * W + "╣")

    # ── GPS Errors ───────────────────────────────────────────
    print("║" + "  📡  GPS STATUS".ljust(W) + "║")
    print("║" + ("─" * W) + "║")
    if gps_count > 0:
        print("║" + f"  ⚠  CRC GPS-fejl fundet:  {gps_count}".ljust(W) + "║")
        print("║" + f"  Linjernumre: {data['gps_errors'][:10]}".ljust(W) + "║")
        if gps_count > 10:
            print("║" + f"     ... og {gps_count - 10} flere".ljust(W) + "║")
    else:
        print("║" + "  ✅  Ingen GPS-fejl fundet".ljust(W) + "║")
    print("╠" + "═" * W + "╣")

    # ── Geomagnetic Calibration ──────────────────────────────
    print("║" + "  🧭  GEOMAGNETISK KALIBRERING".ljust(W) + "║")
    print("║" + ("─" * W) + "║")
    if calib_count > 0:
        print("║" + f"  ⚠  Kalibreringsforsøg:  {calib_count}".ljust(W) + "║")
        first = data["geo_calib_lines"][0]
        last  = data["geo_calib_lines"][-1]
        print("║" + f"  Første forekomst:  linje {first}".ljust(W) + "║")
        print("║" + f"  Sidste forekomst:  linje {last}".ljust(W) + "║")
    else:
        print("║" + "  ✅  Ingen kalibrering aktiv".ljust(W) + "║")
    print("╠" + "═" * W + "╣")

    # ── UVC Stream ───────────────────────────────────────────
    print("║" + "  📹  UVC VIDEO-STREAM".ljust(W) + "║")
    print("║" + ("─" * W) + "║")
    print("║" + f"  Antal samples:        {len(df)}".ljust(W) + "║")
    print("║" + f"  Gennemsnitlig FPS:    {avg_fps:.1f}".ljust(W) + "║")
    print("║" + f"  FPS interval:         {min_fps} – {max_fps}".ljust(W) + "║")
    print("║" + f"  Gns. bitrate:         {avg_bitrate:.0f} KB/s".ljust(W) + "║")
    print("║" + f"  Bitrate interval:     {min_br} – {max_br} KB/s".ljust(W) + "║")
    print("╠" + "═" * W + "╣")

    # ── Extra: Timeouts ──────────────────────────────────────
    print("║" + "  ⏱  TIMEOUTS & ADVARSLER".ljust(W) + "║")
    print("║" + ("─" * W) + "║")
    print("║" + f"  Timeout-advarsler:  {data['timeout_count']}".ljust(W) + "║")
    print("╠" + "═" * W + "╣")

    # ── Final Verdict ────────────────────────────────────────
    print("║" + "" .ljust(W) + "║")
    print("║" + f"  SAMLET STATUS:  {status}".ljust(W) + "║")
    print("║" + "" .ljust(W) + "║")
    print("╚" + "═" * W + "╝")

    # ── Pandas DataFrame summary ─────────────────────────────
    if not df.empty:
        print("\n── UVC Stream Data (pandas DataFrame) ─────────────────")
        print(df.to_string(index=False))
        print("\n── Statistik ──────────────────────────────────────────")
        print(df.describe().to_string())
    print()


# ─── Main ────────────────────────────────────────────────────
def main():
    logfile = sys.argv[1] if len(sys.argv) > 1 else LOG_FILE

    if not os.path.isfile(logfile):
        print(f"❌  Logfil ikke fundet: {logfile}")
        sys.exit(1)

    data = parse_log(logfile)
    df   = build_dataframe(data)
    print_report(data, df)


if __name__ == "__main__":
    main()
