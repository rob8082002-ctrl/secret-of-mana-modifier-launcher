#!/usr/bin/env python3
"""Build a local launcher from a matching modifier runtime or local link inputs."""
import argparse
import json
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
SHARDS = {
    "stamina-release/casts.o": "stamina-release/casts.c",
    "mp-guard/casts.o": "mp-guard/casts.c",
    "mp-guard/world.o": "mp-guard/world.c",
    "mp-guard/upper.o": "mp-guard/upper.c",
}

def run(*cmd, cwd=None):
    subprocess.run(cmd, check=True, cwd=cwd)

def relink(args, work):
    command = json.loads(args.link_command.read_text())
    for object_path, source_path in SHARDS.items():
        matches = [i for i, arg in enumerate(command) if arg.endswith("/" + object_path)]
        if len(matches) != 1:
            raise ValueError(f"Expected one link input ending in {object_path}")
        source = (args.shards / source_path).read_text()
        for function, flag in (("spend_mp", "SOM_PARTY_MP_ENABLED"),
                               ("swing_stamina", "SOM_PARTY_STAMINA_ENABLED")):
            anchor = f"mana_mac_party_{function}(uint32_t stats, uint32_t proposed)\n{{"
            if source.count(anchor) != 1:
                raise ValueError(f"Unexpected hook in {source_path}: {function}")
            source = source.replace(anchor, anchor + f"""
    const char *setting = getenv("{flag}");
    if (setting && setting[0] == '0' && setting[1] == '\\0')
        return proposed;""")
        if source_path.endswith("/world.c"):
            source = '#include "vitarecomp/recomp_rt.h"\n' + source
        cfile = work / f"shard-{matches[0]}.c"
        cfile.write_text(source)
        obj = cfile.with_suffix(".o")
        run("/usr/bin/cc", "-arch", "arm64", "-O2", "-ffp-contract=off",
            "-I", args.source / "vitarecomp/include", "-I", args.source / "native-metal",
            "-c", cfile, "-o", obj)
        command[matches[0]] = str(obj)
    target = work / "mana-runtime"
    command[command.index("-o") + 1] = str(target)
    run(*command, cwd=args.link_directory)
    return target

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, help="Locally built 25725 modifier runtime")
    for option in ("link-command", "link-directory", "shards", "source"):
        parser.add_argument("--" + option, type=Path)
    args = parser.parse_args()
    if not args.runtime and not all((args.link_command, args.link_directory, args.shards, args.source)):
        parser.error("Provide a local modifier runtime or all four local relink inputs.")
    output = args.output.resolve()
    if output.suffix != ".app" or output.exists():
        parser.error("Output must be a new .app path.")
    with tempfile.TemporaryDirectory(prefix="mana-launcher-", dir=output.parent) as directory:
        work = Path(directory)
        runtime = args.runtime or relink(args, work)
        arch = subprocess.check_output(["/usr/bin/lipo", "-archs", runtime], text=True).split()
        if "arm64" not in arch:
            parser.error("Expected an ARM64 runtime.")
        with runtime.open("rb") as stream:
            image = stream.read()
        for key in (b"SOM_RANDI_DAMAGE_CONTROL", b"SOM_PARTY_MP_ENABLED", b"SOM_PARTY_STAMINA_ENABLED"):
            if key + b"\0" not in image:
                parser.error(f"Runtime is missing {key.decode()}.")
        app = work / output.name
        contents = app / "Contents"
        macos = contents / "MacOS"
        macos.mkdir(parents=True)
        shutil.copy2(runtime, macos / "mana-runtime")
        run("/usr/bin/clang", "-arch", "arm64", "-fobjc-arc", "-framework", "AppKit",
            ROOT / "launcher.m", "-o", macos / "Launcher")
        (contents / "Info.plist").write_bytes(plistlib.dumps(dict(
            CFBundleIdentifier="local.mana.modifier.launcher", CFBundleExecutable="Launcher",
            CFBundleName="Secret of Mana Modifier Launcher", CFBundlePackageType="APPL",
            CFBundleVersion="1", CFBundleShortVersionString="0.1.0")))
        run("/usr/bin/codesign", "--force", "--sign", "-", macos / "mana-runtime")
        run("/usr/bin/codesign", "--force", "--sign", "-", app)
        run("/usr/bin/codesign", "--verify", "--deep", "--strict", app)
        app.rename(output)

if __name__ == "__main__":
    main()
