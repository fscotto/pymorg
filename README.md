# 🎶🎶🎶 Pymorg 🎶🎶🎶

> ⚠️ **_DISCLAIMER:_**  This project is in alpha.

This project is designed to automatically recognize and organize music folders.

---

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

## Tests

```bash
python -m unittest
```
