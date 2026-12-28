# 🎶🎶🎶 Pymorg 🎶🎶🎶

> ⚠️ **_DISCLAIMER:_**  This project is in alpha.

This project is designed to automatically recognize and organize music folders.

---

## Requirements

- Linux or another Unix system
- Python 3.12 or newer
- The `libmagic` system library

## Installation

```bash
pip install -r requirements.txt    # or: poetry install
```

With Poetry, prefix the commands below with `poetry run`.

### Dev container

The repository includes a dev container based on Fedora, with the dependencies already installed in the system Python.
In VS Code run **Dev Containers: Reopen in Container**. Rebuild the container after changing `requirements.txt`.

## Usage

This command copies files from A to B and then organizes them in B.

```bash
python main.py -s /your/path/A -d /your/path/B
```

As you can see below, we've got all the options you need.

|  **Options**  |    **Description**    |
|:-------------:|:---------------------:|
|   --src, -s   | source folder to scan |
|  --dest, -d   |  where it copy files  |
| --no-index, -i | do not index copies  |
| --workers, -w | files at once (4)     |
| --verbose, -v | show debug messages   |
| -h, --help    | see usage menù        |

If the run is interrupted, run the same command again: indexed files are skipped.

## How files are organized

Files are copied, never moved, to:

```
<dest>/<artist>/<released> - <album>/<track number> - <title>.<extension>
```

A song that Shazam does not recognize is copied to `<dest>/Unknown/` under its original name.

The index of copied files is `~/.cache/morg/index.db`, shared by all destination folders.

## Online services and speed

- Songs are recognized with Shazam. Track numbers come from the iTunes catalogue.
- Requests are spaced 3 seconds apart, and the program waits when a service limits the rate (HTTP 429).
- Shazam returns the album only in some answers, so a song is sent up to 10 times. If the album never arrives,
  the song is copied to `<dest>/<artist>/0 - Unknown/` and indexed, so later runs skip it.

## Standalone executable

[PyInstaller](https://pyinstaller.org) builds a single file that runs without installing Python or the packages.

### For Rocky Linux 8+ and Fedora

Run this on a host with Podman or Docker (not inside the dev container):

```bash
./packaging/build.sh
```

It builds `dist/pymorg` in a Rocky Linux 8 container. The executable also carries `libmagic` and its database
of file types, so the target system needs neither.

### For the current system only

```bash
pyinstaller --onefile --name pymorg main.py
```

This needs `objdump`, from the `binutils` system package. The dev container has both tools; elsewhere install
`binutils`, then run `pip install pyinstaller -r requirements.txt`. An executable built this way needs a `glibc`
at least as recent as the one of the build machine, so one built in the dev container does not run on Rocky Linux 9
or older. It also needs `libmagic` installed on the target system.

In both cases the executable only runs on the architecture it was built on.

## Tests

```bash
python -m unittest
```
