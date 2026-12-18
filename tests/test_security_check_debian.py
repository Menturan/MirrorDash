"""The weekly Debian check (scripts/security_check/debian.py): which installed packages have a trixie fix that is newer."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("debian", Path(__file__).parent.parent / "scripts" / "security_check" / "debian.py")
debian = importlib.util.module_from_spec(spec)
spec.loader.exec_module(debian)

INDEX = debian.parse_index("""Package: libfoo1
Source: foo (2:9.9-1)
Version: 2:1.0+foo9.9-1

Package: libbar
Version: 2.0-1

Package: libbaz
Version: 3.0-1

Package: libgstreamer-plugins-base1.0-0
Source: gst-plugins-base1.0
Version: 1.26.2-1+deb13u3
""")
RPI = debian.parse_index("Package: raspi-firmware\nVersion: 1:2-1\n\nPackage: rpi-only\nVersion: 5-1+rpt2\n")


def fix(version, status="resolved", urgency="high"):
    return {"releases": {"trixie": {"status": status, "fixed_version": version, "urgency": urgency}}}


TRACKER = {
    "foo": {"CVE-1": fix("2:9.9-1+deb13u1")},  # newer than installed: a hit, found through a binary with another name and number
    "libbar": {"CVE-2": fix("1.0-1")},  # installed is newer: no hit
    "libbaz": {"CVE-3": {"releases": {"trixie": {"status": "open", "urgency": "low"}}}},  # unfixed: counted, no hit
    "gst-plugins-base1.0": {"CVE-4": fix("1.26.2-1+deb13u3")},  # the Pi's +rpt build is older than Debian's fix
    "gst-plugins-good1.0": {"CVE-5": fix("1.26.2-1+deb13u3")},  # never in dpkg's list: checked with base
    "wpewebkit": {"CVE-6": fix("9-1")},  # has its own check
}
PACKAGES = debian.parse_packages("""# apt
libfoo1 2:1.0+foo9.9-1
libbar 2.0-1
libbaz 3.0-1
libgstreamer-plugins-base1.0-0 1.26.2-1+rpt3+deb13u2
raspi-firmware 1:1-1
rpi-only 5-1+rpt1
wpewebkit 1-1
# python
fastapi==0.1
""")


def test_findings_and_what_is_ignored():
    findings, rpi_updates, unfixed, unknown = debian.check(PACKAGES, TRACKER, INDEX, RPI)
    assert set(findings) == {"foo", "gst-plugins-base1.0", "gst-plugins-good1.0"}
    assert findings["foo"]["installed"] == "2:9.9-1" and findings["foo"]["fixed"] == "2:9.9-1+deb13u1"
    assert findings["foo"]["binaries"] == ["libfoo1"] and findings["foo"]["urgency"] == "high"
    assert unfixed == 1
    assert rpi_updates == {"raspi-firmware": ("1:1-1", "1:2-1"), "rpi-only": ("5-1+rpt1", "5-1+rpt2")}
    assert unknown == []


def test_exit_code_follows_findings(tmp_path):
    (tmp_path / "p.txt").write_text("# apt\nlibbar 2.0-1\n")
    (tmp_path / "t.json").write_text('{"libbar": {"CVE-2": {"releases": {"trixie": {"status": "resolved", "fixed_version": "1.0-1"}}}}}')
    (tmp_path / "i").write_text("Package: libbar\nVersion: 2.0-1\n")
    args = [str(tmp_path / "p.txt"), str(tmp_path / "t.json"), "--debian", str(tmp_path / "i"), "--rpi", str(tmp_path / "i")]
    assert debian.main(args) == 0
