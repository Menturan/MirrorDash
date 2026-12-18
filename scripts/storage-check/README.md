# Storage check

What protects a mirror's storage partition and boot partitions (ARCHITECTURE #12 and #58), and how it was checked. `run.sh` runs `check.sh` (the real hydrate and storage-rescue on a loop device) and `boot-writes.sh` (every state a power cut can leave while `cmdline.txt` or `config.txt` is written, through dm-log-writes; `replay.py` reads each back) under Debian, as CI does on every push (`.github/workflows/test.yml`). To run both yourself: `scripts/storage-check/run.sh`, which needs docker and, for the second, the kernel's dm-log-writes.

What each check showed is in [MEASUREMENTS.md](../../MEASUREMENTS.md#the-storage-and-boot-partitions).
