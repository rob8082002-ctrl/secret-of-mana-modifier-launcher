# Secret of Mana Modifier Launcher

**Platforms:** [macOS launcher](#macos-launcher) · [iPhone build](#iphone-build) · [Apple TV source preview](#iphone-and-apple-tv-source-preview)

## iPhone build

**Secret Of Mana HD** is the iPhone port with a native launcher, optional FPS counter, and switches for Invulnerability, Unlimited MP, and 100% Weapon Gauge. The combat switches default to off in the iPhone build.

Build **25725.9** was verified on an iPhone Duo using copied saves. The New Game opening played at its 30 FPS source rate and entered the next scene. A combat replay verified invulnerability and instant weapon-gauge recovery. Unlimited MP passed a logic fixture and awaits an on-device spell test.

See the [mobile build instructions](#iphone-and-apple-tv-source-preview) and [`build-mobile.py`](build-mobile.py) for the source preview and its local prerequisites. The signed iPhone installer and game data are kept private.

## macOS launcher

An Apple Silicon launcher for the local build 25725 of the 2018 Vita remake
port. It adds independent pre-launch switches for invulnerability, unlimited
MP, and the 100% post-swing weapon gauge. It keeps a separate save profile.
All switches start enabled to match the original modifier build.

## Gameplay improvements

- **Optional invulnerability.** Keeps party HP from dropping during boss hits when enabled. Verified on macOS, iPhone, and Apple TV.
- **Optional 100% post-swing weapon gauge.** Refills the gauge immediately after an attack while preserving held-charge behavior. With the modifier off, the normal recovery delay applies.
- **Optional Unlimited MP.** On macOS, a paired enemy-targeted Popoi spell test kept MP at 8 with the toggle on and spent 3 MP with it off. Spell coverage is limited, and the mobile toggle remains unverified.
- **Optional FPS display.** The top-left counter reports newly rendered frames on macOS and is available in the iPhone and Apple TV previews.

The local macOS port also has smoother party following around obstacles, fixes for gaps in music playback, and rendering fixes for the sword behind its stone and party silhouettes behind scenery. These were checked in specific local scenes. The launcher source preview uses a compatible local port build for these runtime improvements.

On mobile, lethal damage can still crash during defeat cleanup. See the physical-device results below for details.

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

## Development check from a local Vita dump

`prepare-vita` is a private development step for the verified PCSB01163
revision. It checks the dump and the matching locally extracted ELF by hash,
regenerates the guest translation, inserts the three combat switches, and
compiles shaders for each selected PSARC member. Keep the work directory
outside the checkout and the dump.

```sh
python3 build.py prepare-vita --dump /path/to/PCSB01163 \
  --elf /path/to/extracted.elf --armrecomp /path/to/armrecomp \
  --nid-db /path/to/nid-db --seeds /path/to/seeds.txt \
  --tools /path/to/local/regeneration-tools \
  --shader-tool /path/to/Vita3K --work /path/to/new-work-directory \
  --member Media/GXM/UI/common.phyre
```

The local tool directory must supply the modifier patcher, the archive
inventory tool with member filtering, and the batch shader translator with
explicit inventory input. Shader compilation uses the Xcode Metal toolchain
and the SPIR-V tools. Runtime-specific shader binding variants, firmware and
boot context preparation, and release overlay linking remain open. Gameplay
and clean-Mac verification apply only after those steps produce a new app.

### Release overlay compile check

`build.py compile-release-objects --release-root PATH --mana-root PATH
--output NEW_DIRECTORY` configures fresh ARM64 Ninja builds for the two
standalone release projects. The texture overlay builds as GNU C11 with
`-O2`; the shadow effect uses `-O2 -ffp-contract=off`. Both objects were
rebuilt from source. The remaining ordered runtime objects and complete
Metal shader generation recipes are outside these two CMake files. A full
clean build and offensive-spell combat test are pending.

The resulting ARM64 release link contains the invulnerability switch but
lacks the unlimited-MP and post-swing-gauge switch hooks. The launcher
builder rejected that binary before packaging. No combat or offensive spell
was exercised with this link. The earlier copied-save results above apply
to the separately built modifier runtime.

### Relinking the modifier overlays

For a release manifest with the 25725 shard layout, pass
`--modifier-source PATH --modifier-shards PATH` to `build.py link-release`.
The linker replaces the four ordered stamina and MP overlay inputs with
freshly compiled local objects. Keeping their original positions preserves
precedence over the base guest object. Invulnerability remains in its
existing release overlay. The launcher checks for all three hooks before
packaging. The ordered shard build uses local lifted shard sources. The
monolithic output of `prepare-vita` is a separate development probe.

Pass `--fps-presenter PATH` with the matching release
`mac_interactive_pad.m` to rebuild the Mac Metal presentation object. The
packaged launcher offers **Show FPS** for runtimes with this support. The
top-left overlay counts new game frames with a rolling
`CACurrentMediaTime()` average and respects the Mac content view insets.
The iOS, iPadOS, and tvOS presentation paths are separate from this launcher.

The new ARM64 modifier link passed the launcher's hook and signature checks.
In copied-save replays, invulnerability preserved HP at 50/45/40 through
boss hits. The off run allowed lethal damage. The post-swing gauge logged
an immediate reset to 100% when enabled. With it disabled, the matched HUD
capture showed 35% while recovering. The Mac FPS build displayed a
top-left 50 FPS readout during the opening logo.

For the separate UIKit host, `build.py prepare-mobile-fps --host ios_app.m
--output NEW_HOST.m` prepares an opt-in overlay using the view's safe-area
layout guide. It reads the mobile app's `ShowFPS` preference at scene
startup. The generated host compiled as ARM64 against the iOS and tvOS
SDKs. The iOS SDK covers iPhone and iPad. This check did not install or run
the mobile build on a device.

On the FPS-enabled ARM64 build, the paired enemy-targeted Popoi spell
replays preserved 8 MP with Unlimited MP on and spent 3 MP (8 → 5) with it
off. Both reached the 3,600-frame stop without a logged guest fault.
This verifies the tested cast. Other offensive routes, including the
previously faulting Fire Bouquet and Change Form routes, were not retested.

## iPhone and Apple TV source preview

`build-mobile.py` is the local overlay and UIKit launcher builder for the
existing Apple ports derived from Mac build 25725. It recompiles the modified
combat shards against the matching device toolchains and links five explicit
overlay objects ahead of the guest archive. It checks all 48 affected symbols
resolve to strong definitions, then emits a local executable for the matching
release bundle. The UIKit launcher offers the three combat toggles and a
safe-area FPS readout. The preview assumes you already have the compatible
local release build trees, compiled release dependencies, and your own game
and firmware inputs. It does not provide a clean-machine build from a dump.

From the repository root, run once for each platform:

```sh
python3 build-mobile.py --base /path/to/local/apple-release \
  --tv /path/to/local/tvos-update-workspace \
  --launcher "$PWD/build.py" --out /path/to/local/output ios
# Repeat with tvos instead of ios for Apple TV.
```

The output directory must exist and must not already contain the selected
platform subdirectory. The base tree supplies the pinned `overlays`,
`overlays-ios`, `overlays-tvos`, and `app-ios` Ninja projects. The TV update
tree supplies `tv`, `tv-build`, and `guest/tv/libmana.a`. Use your own device
provisioning and sign an isolated QA bundle before testing with a copied save.
There are no device identifiers, provisioning profiles, saves, firmware,
game files, generated lifts, or binaries in this preview.

### Physical-device results

- iPhone 15 Pro Max QA 25725.22 and Apple TV 4K QA 25725.82 loaded copied
  saves and verified the top-left FPS readout and instant post-swing gauge
  recovery. With the gauge modifier disabled the bar recovered normally.
- Invulnerability preserved party HP on both devices. The disabled control
  allowed lethal damage, then aborted during defeat cleanup on the missing
  `sceGxmRenderTargetGetDriverMemBlock` guest import (NID `0x49553737`).
- Unlimited MP is wired into both binaries. No successful on-device cast
  was recorded, so its mobile behavior remains unverified. The Mac spell
  result above applies to the Mac build.
- The Apple TV test copy omitted three ending movies to fit available
  storage. The complete local build retained them.

## Credits

Robert McNiel coordinated the port and device testing. OpenAI Codex contributed
launcher and build tooling, modifier integration, FPS overlays, and QA replay
automation for the Mac and mobile previews. The upstream runtime, tools, and
game retain their original authorship and credits.

## Support

[Support Robert McNiel’s porting work on Venmo](https://www.venmo.com/u/Rob808_2002).
