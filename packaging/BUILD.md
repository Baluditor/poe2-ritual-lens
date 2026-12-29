# Build Ritual Lens

Use Windows x64, Git, Python 3.12 with Tcl/Tk, PowerShell 7 and the .NET 10 SDK. From the project root, run these commands in PowerShell.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r packaging\requirements-build.txt
$tools = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
.\packaging\prepare.ps1 -Destination $tools
.\.venv\Scripts\python.exe packaging\build.py --vpk "$tools\tools\vpk.exe"
```

The build runs the tests, freezes the app, verifies recognition and the catalog with a temporary profile, and writes both Windows executables and their SHA-256 files to `release`. It also creates the Velopack package and release manifest. For a separate trial build use `--output` with a fresh directory. If the startup test fails, see the newest `Ritual-test-*.log` under `%TEMP%`.

## Publish a version

The [workflow](../.github/workflows/publish.yml) targets `Baluditor/poe2-ritual-lens`. It runs on pushes to main and supports a manual run on main. Publishing needs GitHub Actions with write access to contents. The client downloads from public GitHub URLs and carries no account token. The live feed becomes available after the first successful publication.

For app changes, increase [VERSION](../VERSION) and update [the release notes](release.md). The publisher builds a full package and, when possible, a delta from the previous release. It verifies the uploaded digests before updating the separate `lens-updates` branch. Rerunning after publication checks the existing package and repairs the feed if necessary. Keep earlier releases available.

The installed app checks for updates on startup when due and every six hours. **Check for updates** starts a manual check. It verifies downloaded files against the public index. A verified app update applies on exit. New catalog data loads at the next start. The Windows builds are unsigned. Restrict write access to the repository because anyone with publishing access can deliver software to users.

## Update the catalog

Run `python packaging/catalogue.py --league "Conquerors of Wraeclast"` in the build environment with the desired league. This fetches market data and reuses icons cached under `.work`. Review the supplemental items in `packaging/supplement.json` against PoE2DB, then review the generated files before committing. Raw downloads, private screenshots and per-user settings stay out of version control.

For a catalog-only update commit `lens/items.json` and `lens/seed.json` without changing VERSION. The revision is the number of main branch commits touching those files. Preserve full history. An update publishes `catalog-v1.json` and `index.json` together. Price refreshes in the app remain independent of this process.
