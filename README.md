# Dara Termux Offline PKG — Collector

This first component collects `.deb` packages for a future offline
installer.

## Files

- `dara_offline_pkg.py` — collector/downloader
- `packages.txt` — extra packages you want to include

## Usage

In Termux:

```sh
termux-setup-storage
python dara_offline_pkg.py
```

The bundle is created under:

`/storage/emulated/0/termuxess/`

The collector creates:

- `packages/` — downloaded `.deb` files
- `metadata/installed.txt` — packages installed when collection started
- `metadata/requested.txt` — complete requested package list
- `metadata/package-info.txt` — package/version/architecture information
- `metadata/deb-files.txt` — downloaded `.deb` filenames
- `logs/download.log` — download results

This collector does not install, remove, upgrade, or downgrade packages.
