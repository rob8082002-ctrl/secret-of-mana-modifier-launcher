#!/usr/bin/env python3
"""Build a local launcher from a matching modifier runtime or local link inputs."""
import argparse
import hashlib
import os
import json
from pathlib import Path
import plistlib
import runpy
import shutil
import subprocess
import sys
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

def replace_modifier_shards(command, source_root, shards, work):
    for object_path, source_path in SHARDS.items():
        matches = [i for i, arg in enumerate(command) if arg.endswith("/" + object_path)]
        if len(matches) != 1:
            raise ValueError(f"Expected one link input ending in {object_path}")
        source = (shards / source_path).read_text()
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
            "-I", source_root / "vitarecomp/include", "-I", source_root / "native-metal",
            "-c", cfile, "-o", obj)
        command[matches[0]] = str(obj)


def relink(args, work):
    command = json.loads(args.link_command.read_text())
    replace_modifier_shards(command, args.source, args.shards, work)
    target = work / "mana-runtime"
    command[command.index("-o") + 1] = str(target)
    run(*command, cwd=args.link_directory)
    return target

def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def prepare_vita(argv):
    parser = argparse.ArgumentParser(description="Regenerate local Vita build inputs for development.")
    for name in ("dump", "elf", "armrecomp", "nid-db", "seeds", "tools", "shader-tool", "work"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--member", action="append", required=True)
    args = parser.parse_args(argv)
    for name, value in vars(args).items():
        if isinstance(value, Path):
            setattr(args, name, value.resolve())
    eboot = args.dump / "eboot.bin"
    archive = args.dump / "Media.psarc"
    scripts = [args.tools / name for name in (
        "inventory-gxp.py", "batch-translate-gxp.py", "apply_mac_combat_modifiers.py")]
    for path in (eboot, archive, args.elf, args.armrecomp, args.seeds, args.shader_tool, *scripts):
        if not path.is_file():
            parser.error(f"Missing input: {path}")
    if not args.nid_db.is_dir():
        parser.error("The NID database must be an existing directory.")
    if digest(eboot) != "adce1e59fc6f3c69c43cbf958cfbf517441f88d12d6d4bdf9a152887be8b9c83":
        parser.error("Unsupported game executable. Expected PCSB01163 from the verified revision.")
    with args.elf.open("rb") as source:
        if source.read(6) != b"\x7fELF\x01\x01":
            parser.error("--elf must point to a locally extracted 32-bit little-endian Vita ELF.")
    if digest(args.elf) != "2506185da7fc3cdc169711b76a5498b7939880a0867cfbaacaecd94fb8b6695c":
        parser.error("The extracted ELF differs from the verified release input.")
    if args.work.exists() or args.work.is_relative_to(args.dump) or args.work.is_relative_to(ROOT):
        parser.error("Choose an unused work directory outside the dump and source checkout.")

    args.work.mkdir(mode=0o700)
    previous_mask = os.umask(0o077)
    try:
        guest = args.work / "mana.c"
        inventory = args.work / "inventory.json"
        run(args.armrecomp, "emit", args.elf, guest, "0", args.nid_db, args.seeds, cwd=args.work)
        run(sys.executable, scripts[2], guest, args.work / "mana-modifiers.c", cwd=args.work)
        members = [part for member in args.member for part in ("--member", member)]
        run(sys.executable, scripts[0], args.dump, args.elf, inventory, *members, cwd=args.work)
        shader_command = (sys.executable, scripts[1], archive, args.shader_tool,
                          args.work / "shaders", *args.member, "--inventory", inventory)
        try:
            run(*shader_command, cwd=args.work)
        except subprocess.CalledProcessError as error:
            if error.returncode != 1:
                raise
            print("Retrying failed shader translations using the populated cache.", file=sys.stderr)
            run(*shader_command, cwd=args.work)
    finally:
        os.umask(previous_mask)


def compile_release_objects(argv):
    parser = argparse.ArgumentParser(description="Recompile the two release overlays with standalone CMake targets.")
    for name in ("release-root", "mana-root", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args(argv)
    release = args.release_root.resolve()
    mana = args.mana_root.resolve()
    output = args.output.resolve()
    if output.exists() or output.is_relative_to(ROOT):
        parser.error("Choose an unused build directory outside the launcher checkout.")
    targets = (("build-source", "texture_swizzled"), ("shadow-provider", "shadow_effect"))
    for directory, _ in targets:
        if not (release / directory / "CMakeLists.txt").is_file():
            parser.error(f"Missing release CMake project: {release / directory}")
    output.mkdir(mode=0o700)
    for directory, target in targets:
        build = output / directory
        run("cmake", "-S", release / directory, "-B", build, "-G", "Ninja",
            "-DCMAKE_OSX_ARCHITECTURES=arm64", "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
            f"-DMANA_ROOT={mana}")
        run("cmake", "--build", build, "--target", target)


def replace_fps_presenter(command, source_root, presenter, work):
    matches = [i for i, arg in enumerate(command) if Path(arg).name == "pad.o"]
    if len(matches) != 1:
        raise ValueError("Expected one release pad.o input.")
    source = presenter.read_text()
    edits = (
        ("    static mana_mac_fps_meter meter;",
         '    const char *enabled = getenv("MANA_MAC_SHOW_FPS");\n'
         "    if (!enabled || strcmp(enabled, \"1\") != 0) return;\n"
         "    static mana_mac_fps_meter meter;"),
        ("    const CGFloat y = presentation_layer.geometryFlipped ? 12 : CGRectGetHeight(bounds) - 36;\n"
         "    const CGRect placement = CGRectMake(12, y, 76, 24);",
         "    const NSEdgeInsets insets = window.contentView.safeAreaInsets;\n"
         "    const CGFloat top = 12 + insets.top;\n"
         "    const CGFloat y = presentation_layer.geometryFlipped ? top : CGRectGetHeight(bounds) - top - 24;\n"
         "    const CGRect placement = CGRectMake(12 + insets.left, y, 76, 24);"),
        ("        update_fps_overlay(frame);\n", ""),
        ("            publish_host_snapshot(texture, queue, frame);",
         "            publish_host_snapshot(texture, queue, frame);\n            update_fps_overlay(frame);"),
        ("        [command presentDrawable:drawable];",
         "        [command presentDrawable:drawable];\n        update_fps_overlay(frame);"),
    )
    for old, new in edits:
        if source.count(old) != 1:
            raise ValueError(f"Unexpected release Metal presenter layout at: {old.strip()}")
        source = source.replace(old, new)
    patched = work / "fps-presenter.m"
    obj = patched.with_suffix(".o")
    patched.write_text(source)
    run("/usr/bin/clang", "-arch", "arm64", "-O2", "-fobjc-arc",
        "-I", source_root / "native-metal", "-I", source_root / "vitarecomp/include",
        "-c", patched, "-o", obj)
    command[matches[0]] = str(obj)


def prepare_mobile_fps(argv):
    parser = argparse.ArgumentParser(description="Prepare an opt-in UIKit FPS overlay in a separate host source.")
    parser.add_argument("--host", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    output = args.output.resolve()
    if output.exists() or output.is_relative_to(ROOT) or output.suffix != ".m":
        parser.error("Choose a new Objective-C file outside the launcher checkout.")
    source = args.host.read_text()
    anchors = (
        ('#import "mac_present.h"', '#import "mac_present.h"\n#include "mac_fps_meter.h"'),
        ("static CAMetalLayer *displayLayer;", """static CAMetalLayer *displayLayer;
static __weak UIView *fpsView;
static atomic_bool mobileFPSEnabled;

static void updateMobileFPS(uint64_t frame)
{
    static mana_mac_fps_meter meter;
    const unsigned fps = mana_mac_fps_sample(&meter, frame, CACurrentMediaTime());
    if (!fps) return;

    dispatch_async(dispatch_get_main_queue(), ^{
        UIView *view = fpsView;
        if (!view) return;
        static UILabel *label;
        if (label.superview != view) {
            [label removeFromSuperview];
            label = [UILabel new];
            label.translatesAutoresizingMaskIntoConstraints = NO;
            label.font = [UIFont monospacedDigitSystemFontOfSize:13 weight:UIFontWeightSemibold];
            label.textColor = UIColor.whiteColor;
            label.backgroundColor = [UIColor colorWithWhite:0.05 alpha:0.76];
            label.textAlignment = NSTextAlignmentCenter;
            label.userInteractionEnabled = NO;
            label.layer.cornerRadius = 8;
            label.clipsToBounds = YES;
            [view addSubview:label];
            UILayoutGuide *safe = view.safeAreaLayoutGuide;
            [NSLayoutConstraint activateConstraints:@[
                [label.topAnchor constraintEqualToAnchor:safe.topAnchor constant:12],
                [label.leftAnchor constraintEqualToAnchor:safe.leftAnchor constant:12],
                [label.widthAnchor constraintEqualToConstant:76],
                [label.heightAnchor constraintEqualToConstant:24],
            ]];
        }
        label.text = [NSString stringWithFormat:@"%u FPS", fps];
    });
}"""),
        ("        [command presentDrawable:drawable];",
         "        [command presentDrawable:drawable];\n"
         '        if (atomic_load(&mobileFPSEnabled)) updateMobileFPS(frame);'),
        ("    displayLayer = (CAMetalLayer *)self.game.view.layer;",
         "    displayLayer = (CAMetalLayer *)self.game.view.layer;\n    fpsView = self.game.view;\n"
         '    atomic_store(&mobileFPSEnabled, [NSUserDefaults.standardUserDefaults boolForKey:@"ShowFPS"]);'),
    )
    for old, new in anchors:
        if source.count(old) != 1:
            raise ValueError(f"Unexpected UIKit Metal presenter layout at: {old.strip()}")
        source = source.replace(old, new)
    output.write_text(source)


def link_release(argv):
    parser = argparse.ArgumentParser(description="Link the ordered release manifest in a new directory.")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--link-directory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--modifier-source", type=Path)
    parser.add_argument("--modifier-shards", type=Path)
    parser.add_argument("--fps-presenter", type=Path, help="Matching release mac_interactive_pad.m")
    parser.add_argument("--map-root", nargs=2, metavar=("RECORDED", "LOCAL"), action="append", default=[])
    args = parser.parse_args(argv)
    if bool(args.modifier_source) != bool(args.modifier_shards):
        parser.error("Provide both --modifier-source and --modifier-shards, or neither.")
    if args.fps_presenter and not args.modifier_source:
        parser.error("--fps-presenter requires the modifier source and shard paths.")
    command = json.loads(args.manifest.read_text())
    if (not isinstance(command, list) or not all(isinstance(arg, str) for arg in command)
            or command.count("-o") != 1 or command[-1] == "-o"
            or Path(command[0]).name not in {"cc", "clang"}):
        parser.error("Expected a compiler argv array with one output.")
    output = args.output.resolve()
    if output.exists() or not output.parent.is_dir():
        parser.error("Choose a new output in an existing directory.")
    mappings = [(Path(old), Path(new).resolve()) for old, new in args.map_root]
    mappings.sort(key=lambda entry: len(entry[0].parts), reverse=True)
    directory = args.link_directory.resolve()
    output_index = command.index("-o") + 1
    command[0] = "/usr/bin/clang"
    command[output_index] = str(output)
    missing = []
    for index, arg in enumerate(command[1:], 1):
        path = Path(arg)
        if index == output_index or arg.startswith("-") or path.suffix not in {".o", ".a", ".dylib"}:
            continue
        for old, new in mappings:
            if path.is_relative_to(old):
                path = new / path.relative_to(old)
                break
        path = directory / path
        if not path.is_file():
            missing.append(str(path))
        command[index] = str(path)
    if missing:
        parser.error("Missing ordered link inputs:\n" + "\n".join(dict.fromkeys(missing)))
    with tempfile.TemporaryDirectory(prefix=".mana-overlays-", dir=output.parent) as temporary:
        if args.modifier_source:
            replace_modifier_shards(command, args.modifier_source.resolve(),
                                    args.modifier_shards.resolve(), Path(temporary))
        if args.fps_presenter:
            replace_fps_presenter(command, args.modifier_source.resolve(),
                                  args.fps_presenter.resolve(), Path(temporary))
        run(*command, cwd=output.parent)
    run("/usr/bin/lipo", "-verify_arch", "arm64", output)


def stage_release_resources(argv):
    parser = argparse.ArgumentParser(description="Stage resources using the port's release boot configuration.")
    for name in ("config", "shader-root", "firmware", "elf", "dump", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args(argv)
    for name, path in vars(args).items():
        setattr(args, name, path.resolve())
    if args.output.exists() or args.output.is_relative_to(ROOT):
        parser.error("Choose an unused resource directory outside the source checkout.")
    config = runpy.run_path(str(args.config))
    shaders = {}
    config["configure_shaders"](shaders, args.shader_root)
    if not shaders:
        parser.error("No release shader bindings found.")
    boot = [args.elf if name == "mana.elf" else args.firmware / name
            for name in config["BOOT_FILES"]]
    media_files = [Path("Media.psarc"), Path("sce_sys/param.sfo")]
    missing = [path for path in [*boot, *map(Path, shaders.values()),
                               *(args.dump / item for item in media_files)] if not path.is_file()]
    if missing or not (args.dump / "Media").is_dir():
        parser.error("Missing boot resources: " + ", ".join(map(str, missing or [args.dump / "Media"])))
    with tempfile.TemporaryDirectory(prefix=".release-resources-", dir=args.output.parent) as directory:
        work = Path(directory)
        resources = work / "Resources"
        runtime = resources / "RuntimeData"
        runtime.mkdir(parents=True)
        app0 = resources / "GameData"
        shutil.copytree(args.dump / "Media", app0 / "Media", ignore=shutil.ignore_patterns(".DS_Store"))
        for name in media_files:
            target = app0 / name
            target.parent.mkdir(parents=True, exist_ok=True)
            run("/bin/cp", "-c", args.dump / name, target)
        def copy_resource(source, relative):
            target = runtime / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            return str(target.relative_to(resources))

        arguments = [copy_resource(path, Path("input") / name)
                     for name, path in zip(config["BOOT_FILES"], boot)]
        assets = {"MANA_APP0_root": "GameData"}
        for name, path in shaders.items():
            assets[name] = copy_resource(path, Path(path).relative_to(args.shader_root))
        shutil.copyfile(args.config.parent / "inventory-gxp.py", work / "inventory-gxp.py")
        textures = {}
        for name in ("bridge", "dirt", "ground_cover", "waterfall_normal"):
            config[f"configure_{name}_texture"](textures, work, args.dump, required=True)
        for name, path in textures.items():
            assets[name] = copy_resource(path, Path(path).relative_to(work))
        (resources / "Boot.plist").write_bytes(plistlib.dumps({"Arguments": arguments, "Assets": assets}))
        resources.rename(args.output)
    print(f"Staged {len(boot)} boot inputs, {len(shaders)} shader bindings and {len(textures)} textures.")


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
            CFBundleVersion="1", CFBundleShortVersionString="0.1.0",
            ManaHasFPSOverlay=b"MANA_MAC_SHOW_FPS\0" in image)))
        run("/usr/bin/codesign", "--force", "--sign", "-", macos / "mana-runtime")
        run("/usr/bin/codesign", "--force", "--sign", "-", app)
        run("/usr/bin/codesign", "--verify", "--deep", "--strict", app)
        app.rename(output)

if __name__ == "__main__":
    if sys.argv[1:2] == ["prepare-vita"]:
        prepare_vita(sys.argv[2:])
    elif sys.argv[1:2] == ["compile-release-objects"]:
        compile_release_objects(sys.argv[2:])
    elif sys.argv[1:2] == ["prepare-mobile-fps"]:
        prepare_mobile_fps(sys.argv[2:])
    elif sys.argv[1:2] == ["link-release"]:
        link_release(sys.argv[2:])
    elif sys.argv[1:2] == ["stage-release-resources"]:
        stage_release_resources(sys.argv[2:])
    else:
        main()
