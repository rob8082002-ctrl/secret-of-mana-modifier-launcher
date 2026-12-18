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
