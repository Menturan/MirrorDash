#!/usr/bin/env python3
"""Which packages in an OS image have a fix in Debian that the image doesn't carry?

    debian.py PACKAGES.txt TRACKER.json --debian Packages.xz ... --rpi Packages.gz ...

PACKAGES.txt is the OS build's package list (`<binary> <version>` lines under `# apt`), TRACKER.json
Debian's security tracker (https://security-tracker.debian.org/tracker/data/json). Prints a Markdown
section; exit 1 when a package has a trixie fix newer than the installed version. A rebuild installs
Debian's current packages, so every such fix arrives with the next OS build.
Raspberry Pi's own packages (kernel, firmware) are not Debian's: they are only listed, never red.
"""
import argparse
import gzip
import lzma
import re
import subprocess
import sys
from functools import cache, cmp_to_key

SKIP = {"wpewebkit", "libwpewebkit-2.0-1"}  # WPE has its own check (Menturan/mirrordash-wpe)
RPI_SOURCES = {"linux", "raspi-firmware"}  # Debian's versions of these are a different series
# The image copies plugins out of the gst-plugins-good .deb (step_media), so dpkg never lists it. Debian builds
# good and base from one release with equal version numbers, so base's installed version stands in for good's.
# ponytail: breaks if Debian ever versions them apart; the list then shows no good, base still checks.
ALSO_CHECKED = {"gst-plugins-base1.0": ["gst-plugins-good1.0"]}
URGENCY = ["unimportant", "not yet assigned", "end-of-life", "low", "low*", "medium", "medium*", "high", "high*"]


def read_text(path: str) -> str:
    opener = lzma.open if path.endswith(".xz") else gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as f:
        return f.read()


def parse_index(text: str) -> dict[str, list[tuple[str, str, str]]]:
    """binary -> [(version, source, source version)] from a Packages index."""
    out: dict[str, list[tuple[str, str, str]]] = {}
    for stanza in text.split("\n\n"):
        fields = {}
        for line in stanza.splitlines():
            if line[:1] not in (" ", "\t") and ": " in line:
                key, _, value = line.partition(": ")
                fields[key] = value
        if "Package" not in fields:
            continue
        version = fields["Version"]
        source, _, rest = fields.get("Source", fields["Package"]).partition(" (")
        out.setdefault(fields["Package"], []).append((version, source, rest.rstrip(")") or version))
    return out


def parse_packages(text: str) -> dict[str, str]:
    """The `# apt` section of the package list: binary -> installed version."""
    pkgs, section = {}, None
    for line in text.splitlines():
        if line.startswith("#"):
            section = line[1:].strip()
        elif section == "apt" and len(line.split()) == 2:
            name, version = line.split()
            pkgs[name] = version
    return pkgs


@cache
def newer(a: str, b: str) -> bool:
    """dpkg's verdict: is version a newer than b?"""
    return subprocess.run(["dpkg", "--compare-versions", a, "gt", b]).returncode == 0


def source_version(installed: str, version: str, src_version: str) -> str:
    """The installed binary's source version. Some binaries carry another number (libtalloc2 2:2.4.3+samba4.22.11-0
    is built from samba 2:4.22.11-0): the archive's pair (version, src_version) shows what differs and the
    installed version gets the same swap."""
    # ponytail: assumes only the front differs and the tails match; anything else falls back to the binary version
    n = 0
    while n < min(len(version), len(src_version)) and version[-1 - n] == src_version[-1 - n]:
        n += 1
    head, src_head = version[: len(version) - n], src_version[: len(src_version) - n]
    return src_head + installed[len(head):] if installed.startswith(head) else installed


def source_of(binary: str, installed: str, debian: dict, rpi: dict) -> tuple[str, str, bool]:
    """(source, installed source version, Raspberry Pi's own). A binary Debian doesn't ship is the Pi's."""
    for index, is_rpi in ((debian, False), (rpi, True)):
        entries = index.get(binary)
        if entries:
            version, source, src_version = next((e for e in entries if e[0] == installed), entries[-1])
            return source, source_version(installed, version, src_version), is_rpi or source in RPI_SOURCES
    return binary, installed, True


def urgency_rank(urgency: str) -> int:
    return URGENCY.index(urgency) if urgency in URGENCY else -1


def check(pkgs: dict[str, str], tracker: dict, debian: dict, rpi: dict):
    """(findings, rpi_updates, unfixed, unknown): see the module docstring."""
    sources: dict[str, tuple[str, list[str]]] = {}  # Debian source -> (installed source version, its binaries)
    rpi_updates, unknown = {}, []
    for binary, installed in sorted(pkgs.items()):
        if binary in SKIP:
            continue
        source, src_version, is_rpi = source_of(binary, installed, debian, rpi)
        if not is_rpi:
            # Pi rebuilds of Debian packages carry +rptN (1.26.2-1+rpt3+deb13u2), which sorts above Debian's own fix
            sources.setdefault(source, (re.sub(r"\+rpt\d+", "", src_version), []))[1].append(binary)
            continue
        newest = max((e[0] for e in rpi.get(binary, [])), key=cmp_to_key(compare), default=None)
        if newest and newer(newest, installed):
            rpi_updates[binary] = (installed, newest)
        if source not in RPI_SOURCES and binary not in rpi:
            unknown.append(binary)
    for source, (version, _) in list(sources.items()):
        for extra in ALSO_CHECKED.get(source, []):
            sources[extra] = (version, [])
    findings, unfixed = {}, 0
    for source, (version, binaries) in sorted(sources.items()):
        for cve, info in tracker.get(source, {}).items():
            release = info.get("releases", {}).get("trixie")
            if not release:
                continue
            fixed = release.get("fixed_version")
            if not fixed or fixed == "0":
                unfixed += release.get("status") == "open"
            elif newer(fixed, version):
                f = findings.setdefault(source, {"binaries": binaries, "installed": version, "fixed": fixed, "cves": [], "urgency": ""})
                if newer(fixed, f["fixed"]):
                    f["fixed"] = fixed
                f["cves"].append(cve)
                if urgency_rank(release.get("urgency", "")) > urgency_rank(f["urgency"]):
                    f["urgency"] = release["urgency"]
    return findings, rpi_updates, unfixed, unknown


def compare(a: str, b: str) -> int:
    return 1 if newer(a, b) else -1 if newer(b, a) else 0


def report(findings, rpi_updates, unfixed, unknown) -> str:
    lines = ["## Debian packages", ""]
    if findings:
        lines += [f"{len(findings)} source package(s) have a fix in Debian trixie that the newest OS build lacks. "
                  "A rebuild installs it.", "",
                  "| Source (binaries) | Installed | Fixed in | Urgency | CVEs |", "| :--- | :--- | :--- | :--- | :--- |"]
        for source, f in sorted(findings.items()):
            cves = sorted(set(f["cves"]))
            shown = ", ".join(cves[:8]) + (f" and {len(cves) - 8} more" if len(cves) > 8 else "")
            lines.append(f"| `{source}` ({', '.join(f'`{b}`' for b in sorted(f['binaries'])) or 'copied out of a .deb at build time'}) | `{f['installed']}` "
                         f"| `{f['fixed']}` | {f['urgency'] or '-'} | {shown} |")
    else:
        lines.append("Every installed package has Debian's newest trixie fixes.")
    lines += ["", f"{unfixed} open CVE(s) in installed packages have no fix in Debian yet; a rebuild changes nothing for them."]
    if rpi_updates:
        lines += ["", "Raspberry Pi's own packages with a newer version in its archive (not red; review per the kernel review routine):", ""]
        lines += [f"- `{b}`: `{old}` -> `{new}`" for b, (old, new) in sorted(rpi_updates.items())]
    if unknown:
        lines += ["", "Not found in any archive index (not checked): " + ", ".join(f"`{b}`" for b in unknown)]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("packages")
    ap.add_argument("tracker")
    ap.add_argument("--debian", nargs="+", required=True)
    ap.add_argument("--rpi", nargs="+", required=True)
    args = ap.parse_args(argv)
    import json
    with open(args.packages) as f:
        pkgs = parse_packages(f.read())
    with open(args.tracker) as f:
        tracker = json.load(f)
    debian, rpi = {}, {}
    for paths, index in ((args.debian, debian), (args.rpi, rpi)):
        for path in paths:
            for name, entries in parse_index(read_text(path)).items():
                index.setdefault(name, []).extend(entries)
    findings, rpi_updates, unfixed, unknown = check(pkgs, tracker, debian, rpi)
    print(report(findings, rpi_updates, unfixed, unknown))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
