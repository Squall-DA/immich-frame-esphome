#!/usr/bin/env python3
"""Validate the Immich Frame project without hardware.

1. Every YAML file parses, has no tabs, and the core package contains
   the components the design relies on (online_image, http_request,
   json, the Immich scripts).
2. If `esphome` is on PATH, run `esphome config` on each flashable
   example (the generic 800x480 template is intentionally skipped:
   it has no display block until the user adds one).

Usage: python3 tests/validate.py
Exit code 0 = all checks that could run passed.
"""
import subprocess
import sys
from pathlib import Path

import yaml

# ESPHome YAML uses custom tags (!secret, !lambda, !include, ...).
# Treat any unknown tag as its plain scalar/sequence/mapping value so
# the files still parse-check here; `esphome config` does the real
# tag handling below.
def _unknown_tag(loader, tag_suffix, node):
    if isinstance(node, yaml.ScalarNode):
        return loader.construct_scalar(node)
    if isinstance(node, yaml.SequenceNode):
        return loader.construct_sequence(node, deep=True)
    return loader.construct_mapping(node, deep=True)


yaml.SafeLoader.add_multi_constructor("!", _unknown_tag)

ROOT = Path(__file__).resolve().parent.parent
FAILURES = []


def check(name, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f" — {detail}" if detail else ""))
    if not ok:
        FAILURES.append(name)


def load_yaml(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def main():
    yaml_files = sorted(ROOT.rglob("*.yaml")) + sorted(ROOT.rglob("*.yml"))
    yaml_files = [
        p for p in yaml_files
        if "secrets.yaml" not in p.name
        and ".venv" not in p.parts
        and ".esphome" not in p.parts
    ]
    check("yaml files found", len(yaml_files) >= 5, f"{len(yaml_files)} files")

    for path in yaml_files:
        rel = path.relative_to(ROOT)
        text = path.read_text(encoding="utf-8")
        check(f"{rel}: no tabs", "\t" not in text)
        try:
            load_yaml(path)
            check(f"{rel}: parses as YAML", True)
        except Exception as exc:  # noqa: BLE001 - report and continue
            check(f"{rel}: parses as YAML", False, str(exc))

    core = load_yaml(ROOT / "packages" / "immich_frame.yaml")
    core_text = (ROOT / "packages" / "immich_frame.yaml").read_text(encoding="utf-8")
    check("core: online_image present", "online_image" in core_text)
    check("core: http_request present", "http_request" in core, "top-level key")
    check("core: json present", "json" in core, "top-level key")
    check("core: search/random used", "/api/search/random" in core_text)
    check("core: removed GET /assets/random not used",
          "/api/assets/random" not in core_text)
    check("core: thumbnail endpoint used", "/thumbnail?size=" in core_text)
    check("core: x-api-key header used", "x-api-key" in core_text)
    check("core: no api key in a URL", "apiKey=" not in core_text and "?key=" not in core_text)
    check("core: scripts present",
          "immich_fetch_batch" in core_text and "immich_show_next" in core_text)
    check("core: prefetch ring of 4 online_image slots",
          all(f"immich_photo_{i}" in core_text for i in range(4)))
    check("core: prefetch_count substitution",
          "prefetch_count" in core_text)
    check("core: ring images not double-buffered",
          "double_buffer: false" in core_text)
    check("core: no single immich_photo image left",
          "id: immich_photo\n" not in core_text)
    check("core: no image_double_buffer substitution left",
          "image_double_buffer" not in core_text)
    check("core: clock/weather present",
          "immich_clock_time" in core_text and "immich_fetch_weather" in core_text
          and "open-meteo.com" in core_text)
    check("core: weather is ZIP-based",
          "weather_zip" in core_text and "immich_geocode_weather" in core_text
          and "geocoding-api.open-meteo.com" in core_text)
    check("core: no lat/lon weather substitutions left",
          "  weather_lat:" not in core_text and "  weather_lon:" not in core_text)
    check("core: runtime settings entities present",
          all(x in core_text for x in [
              "immich_album_ids", "immich_person_ids",
              "immich_weather_zip", "immich_display_on_time",
              "immich_display_off_time", "immich_schedule_switch",
              "immich_clock_weather_switch",
              "immich_photo_date_switch",
              "immich_restore_defaults",
              "immich_apply_filter_change"]))
    web_text = (ROOT / "packages" / "immich_frame_web.yaml").read_text(encoding="utf-8")
    check("web: authenticated local settings page",
          "web_server:" in web_text and "local: true" in web_text
          and "type: digest" in web_text
          and "!secret web_password" in web_text)

    # No home-location defaults: the old lat/lon substitutions are
    # gone (checked above) and the location is a ZIP code. The old
    # values are deliberately NOT listed here as string literals —
    # putting them in this test would keep them in the repo.

    lvgl_text = (ROOT / "packages" / "immich_frame_lvgl.yaml").read_text(encoding="utf-8")
    check("lvgl: backdrop widgets present",
          all(f"immich_backdrop_{i}" in lvgl_text for i in range(4)))
    check("lvgl: layout script present", "immich_update_layout" in lvgl_text)
    check("lvgl: no grey screen background",
          "immich_bg_base" in lvgl_text and "disp_bg_color" not in lvgl_text)

    # ESPHome config check, if available. Prefer the esphome next to
    # the Python running this script (e.g. the project .venv), then PATH.
    import shutil

    esphome_bin = Path(sys.executable).parent / "esphome"
    esphome_cmd = str(esphome_bin) if esphome_bin.exists() else shutil.which("esphome")
    if not esphome_cmd:
        print("SKIP  esphome config — `esphome` not on PATH "
              "(pip install esphome, then re-run)")
    else:
        version = subprocess.run([esphome_cmd, "version"], capture_output=True, text=True)
        print(f"INFO  esphome: {version.stdout.strip()}")
        # Run config checks on a temp copy with dummy secrets, so the
        # real repo never needs a secrets.yaml to validate.
        import shutil
        import tempfile

        dummy_secrets = (
            'wifi_ssid: "TESTSSID"\n'
            'wifi_password: "TESTPASSWORD"\n'
            # Random test-only key (not a real credential); all-zeros
            # keys are rejected by ESPHome, so do not use AAAA... here.
            'api_encryption_key: "b4fUJqeheQsavbkwfpcAoqPt4rRGRFxOCAeYaxI+tbA="\n'
            'ota_password: "test-ota-password"\n'
            'immich_api_key: "test-immich-api-key"\n'
            'web_username: "admin"\n'
            'web_password: "test-web-password"\n'
        )
        for example in [
            "examples/generic-ili9341-320x240.yaml",
            "examples/waveshare-esp32-s3-touch-lcd-5.yaml",
            "examples/waveshare-esp32-s3-touch-lcd-5b-1024x600.yaml",
        ]:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_root = Path(tmp) / "immich-frame-esphome"
                shutil.copytree(ROOT, tmp_root, ignore=shutil.ignore_patterns(
                    ".esphome", ".venv", "__pycache__"))
                # ESPHome resolves secrets.yaml next to the device file.
                (tmp_root / "secrets.yaml").write_text(dummy_secrets, encoding="utf-8")
                (tmp_root / "examples" / "secrets.yaml").write_text(
                    dummy_secrets, encoding="utf-8")
                # !secret inside a locally included package resolves
                # next to that package file.
                (tmp_root / "packages" / "secrets.yaml").write_text(
                    dummy_secrets, encoding="utf-8")
                # Point the example at the temp copy's packages
                # instead of GitHub main, so validation tests this
                # checkout (including not-yet-pushed package files).
                example_path = tmp_root / example
                example_text = example_path.read_text(encoding="utf-8")
                import re

                def local_packages(match):
                    files = re.findall(r"- (packages/[\w.]+\.yaml)",
                                         match.group(0))
                    lines = ["packages:"]
                    for f in files:
                        name = Path(f).stem
                        lines.append(
                            f"  {name}: !include {tmp_root / f}")
                    return "\n".join(lines) + "\n"

                example_text = re.sub(
                    r"packages:\n(?:  .*\n|      .*\n)+?    refresh: 1d\n",
                    local_packages, example_text, count=1)
                example_path.write_text(example_text, encoding="utf-8")
                result = subprocess.run(
                    [esphome_cmd, "config", str(tmp_root / example)],
                    capture_output=True, text=True, timeout=300, cwd=tmp_root,
                )
            ok = result.returncode == 0
            detail = ""
            if not ok:
                detail = (result.stdout + result.stderr)[-2000:].strip().replace("\n", " | ")
            check(f"esphome config: {example}", ok, detail)

    print()
    if FAILURES:
        print(f"{len(FAILURES)} check(s) failed: {', '.join(FAILURES)}")
        return 1
    print("All checks that could run passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
