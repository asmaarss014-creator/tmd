#!/usr/bin/env python3
"""
Dara Termux Offline PKG
Package collector / .deb downloader.

Creates:
  /sdcard/termuxess/
      packages/       downloaded .deb files
      metadata/       package lists and information
      logs/           download log

It collects currently installed packages plus packages listed in
packages.txt, then downloads their current .deb files from the active
Termux repositories.

This script DOES NOT install anything.
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

# Android shared storage exposed by "termux-setup-storage".
STORAGE_CANDIDATES = (
    "/sdcard",
    "/storage/emulated/0",
)

TARGET_NAME = "termuxess"


def find_storage():
    for path in STORAGE_CANDIDATES:
        if os.path.isdir(path) and os.access(path, os.W_OK):
            return Path(path)
    return None


def run(command, cwd=None):
    return subprocess.run(
        command,
        cwd=str(cwd) if cwd else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )


def command_exists(command):
    return shutil.which(command) is not None


def read_extra_packages(path):
    if not path.exists():
        return []

    packages = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()

        # Ignore blank lines and comments.
        if not line or line.startswith("#"):
            continue

        # Accept only normal package names.
        if re.fullmatch(r"[A-Za-z0-9.+:_-]+", line):
            packages.append(line)

    return packages


def get_installed_packages():
    result = run(
        ["dpkg-query", "-W", "-f=${Package}\n"]
    )

    if result.returncode != 0:
        print("ERROR: Could not read the installed package list.")
        print(result.stdout)
        sys.exit(1)

    return {
        line.strip()
        for line in result.stdout.splitlines()
        if line.strip()
    }


def get_package_version(package):
    result = run(
        ["dpkg-query", "-W", "-f=${Version}", package]
    )

    if result.returncode != 0:
        return ""

    return result.stdout.strip()


def get_package_architecture(package):
    result = run(
        ["dpkg-query", "-W", "-f=${Architecture}", package]
    )

    if result.returncode != 0:
        return ""

    return result.stdout.strip()


def get_deb_files(directory):
    return sorted(directory.glob("*.deb"))


def main():
    print("=" * 60)
    print("DARA TERMUX OFFLINE PKG")
    print("Package Collector")
    print("=" * 60)

    # Check shared-storage access.
    storage = find_storage()

    if storage is None:
        print()
        print("ERROR: Shared storage is unavailable or not writable.")
        print()
        print("Run this command in Termux first:")
        print("  termux-setup-storage")
        print()
        print("Then run this script again.")
        sys.exit(1)

    target = storage / TARGET_NAME
    packages_dir = target / "packages"
    metadata_dir = target / "metadata"
    logs_dir = target / "logs"

    packages_dir.mkdir(parents=True, exist_ok=True)
    metadata_dir.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)

    # Required Termux tools.
    for command in ("dpkg-query", "apt-get"):
        if not command_exists(command):
            print(f"ERROR: Required command not found: {command}")
            sys.exit(1)

    # packages.txt is kept beside this Python script.
    extra_file = Path(__file__).resolve().parent / "packages.txt"
    extra_packages = read_extra_packages(extra_file)

    print(f"\nTarget directory:")
    print(f"  {target}")

    print("\nReading installed packages...")
    installed = get_installed_packages()
    print(f"  Installed packages found: {len(installed)}")

    print(f"  Additional packages requested: {len(extra_packages)}")

    # Combine installed packages and manually requested packages.
    all_packages = sorted(installed.union(extra_packages))

    # Save the complete requested package list.
    (metadata_dir / "requested.txt").write_text(
        "\n".join(all_packages) + "\n",
        encoding="utf-8",
    )

    # Save the packages that were installed when collection started.
    (metadata_dir / "installed.txt").write_text(
        "\n".join(sorted(installed)) + "\n",
        encoding="utf-8",
    )

    # Existing .deb files are preserved.
    existing_debs = get_deb_files(packages_dir)
    existing_names = {deb.name for deb in existing_debs}

    log_file = logs_dir / "download.log"

    successful = 0
    failed = 0
    skipped_deb = 0

    with log_file.open("a", encoding="utf-8") as log:
        log.write("\n" + "=" * 60 + "\n")
        log.write("Dara Termux Offline PKG collection started\n")

        for index, package in enumerate(all_packages, 1):
            print(f"\n[{index}/{len(all_packages)}] {package}")

            # If a package was manually requested but is already installed,
            # we still download its .deb because this is a BACKUP/collection
            # operation. Installation decisions belong to the future installer.
            version = get_package_version(package)
            architecture = get_package_architecture(package)

            if version:
                print(f"  Installed version: {version}")
            if architecture:
                print(f"  Architecture: {architecture}")

            # apt-get download places the .deb in the current directory.
            before = {p.name for p in get_deb_files(packages_dir)}

            result = run(
                ["apt-get", "download", package],
                cwd=packages_dir,
            )

            after = {p.name for p in get_deb_files(packages_dir)}
            new_files = sorted(after - before)

            if result.returncode == 0 and new_files:
                for filename in new_files:
                    print(f"  SUCCESS: {filename}")
                    log.write(f"SUCCESS {package} {filename}\n")
                    successful += 1
            elif result.returncode == 0:
                # apt may report success while the target .deb already exists.
                print("  SKIPPED: .deb already present or no new file created.")
                log.write(f"SKIPPED {package} already-present\n")
                skipped_deb += 1
            else:
                print("  FAILED: download error")
                print("  " + result.stdout.strip().replace("\n", "\n  "))
                log.write(f"FAILED {package}\n")
                log.write(result.stdout + "\n")
                failed += 1

    # Create package information for everything currently installed.
    print("\nWriting package metadata...")

    metadata_lines = []
    for package in sorted(all_packages):
        version = get_package_version(package)
        architecture = get_package_architecture(package)
        status = "installed-at-collection" if package in installed else "additional-request"

        metadata_lines.append(
            f"{package}\t{version}\t{architecture}\t{status}"
        )

    (metadata_dir / "package-info.txt").write_text(
        "PACKAGE\tVERSION\tARCHITECTURE\tSOURCE_STATUS\n"
        + "\n".join(metadata_lines)
        + "\n",
        encoding="utf-8",
    )

    # Record the downloaded files.
    (metadata_dir / "deb-files.txt").write_text(
        "\n".join(p.name for p in get_deb_files(packages_dir)) + "\n",
        encoding="utf-8",
    )

    print("\n" + "=" * 60)
    print("COLLECTION FINISHED")
    print("=" * 60)
    print(f"Package requests : {len(all_packages)}")
    print(f"Downloaded .deb  : {successful}")
    print(f"Existing/skipped  : {skipped_deb}")
    print(f"Failed downloads  : {failed}")
    print()
    print(f"Offline package directory:")
    print(f"  {packages_dir}")
    print()
    print("No packages were installed or removed by this script.")
    print("Run it again later to add more packages.")
    print("=" * 60)


if __name__ == "__main__":
    main()
