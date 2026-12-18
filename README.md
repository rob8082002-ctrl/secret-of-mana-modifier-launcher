# Secret of Mana Modifier Launcher

An Apple Silicon launcher for the local build 25725 of the 2018 Vita remake
port. It adds independent pre-launch switches for invulnerability, unlimited
MP, and the 100% post-swing weapon gauge. It keeps a separate save profile.
All switches start enabled to match the original modifier build.

## Local setup

Requirements are Apple Silicon macOS, Python 3, Xcode command-line tools,
and the matching local Secret of Mana Mac port and build inputs. The existing
runtime uses the FFmpeg ABI from the original build (libavformat and
libavcodec major 63).

If you already built the modifier runtime locally:

```sh
python3 build.py --runtime /path/to/local/mana-runtime --output "./Secret of Mana Modifier Launcher.app"
```

To rebuild the four modified guest shards and link the runtime locally:

```sh
python3 build.py --source /path/to/local/port-source \
  --link-command /path/to/local/runtime-final.link.json \
  --link-directory /path/to/local/integrated-build \
  --shards /path/to/local/gaia-sweep \
  --output "./Secret of Mana Modifier Launcher.app"
```

Use the build 25725 link argument array and its corresponding compiled
objects and generated shard tree. The script expects the original
`mp-guard` and `stamina-release` shard directories. Those inputs are local
prerequisites. This preview covers the launcher and modifier relink, and
requires the existing port toolchain to generate the base runtime from Vita
files.

Open the launcher and select your locally built Secret of Mana 25725 app.
The launcher reads its runtime resources in place and signs the new wrapper
locally. To change the imported app, run:

```sh
open -na "./Secret of Mana Modifier Launcher.app" --args --import
```

Game assets, generated guest code, runtime binaries, saves and keys stay
local. The source preview contains the builder and launcher only.

## Verification

The modifier runtime passed paired copied-save tests on Apple Silicon.
Boss attacks preserved HP only with invulnerability enabled. Ice Saber
left Primm at 8 MP with Unlimited MP enabled and 6 MP with it disabled.
The weapon gauge reset to 100% immediately only with its modifier enabled.
Separate offensive spell routes still hit guest runtime faults.
