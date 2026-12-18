"""Build the modifier overlay and UIKit presenter against local release build trees."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import shlex
import subprocess

p=argparse.ArgumentParser()
for flag in ('base','tv','launcher','out'):
    p.add_argument('--'+flag, type=Path, required=True)
p.add_argument('platform',choices=['ios','tvos'])
a=p.parse_args()
out=a.out/a.platform
out.mkdir()
tv=a.platform=='tvos'
build=a.tv/'tv-build' if tv else a.base/'app-ios'
host=(a.tv/'tv' if tv else a.base/'ios-project')/'ios_app.m'
source_archive=a.tv/'guest/tv/libmana.a' if tv else a.base/'libmana-ios.a'
overlay_build=a.base/f'overlays-{a.platform}'

def commands(build,target):
    return subprocess.check_output(['ninja','-C',build,'-t','commands',target],text=True).splitlines()

def replace_once(text,anchor,replacement):
    if text.count(anchor)!=1:
        raise ValueError(f'Unexpected source anchor {anchor!r}')
    return text.replace(anchor,replacement)

def compile_like(build,cmd,source,output):
    args=shlex.split(cmd)
    for flag in ('-MF','-MT'):
        if flag in args:
            i=args.index(flag)
            del args[i:i+2]
    if '-MD' in args:
        args.remove('-MD')
    args[args.index('-c')+1]=str(source)
    args[args.index('-o')+1]=str(output)
    subprocess.run(args,cwd=build,check=True)

def patch_overlay(n):
    name=f'layer_{n:02}.c'
    src=a.base/'overlays'/name
    txt=src.read_text()
    for function,flag in [('spend_mp','SOM_PARTY_MP_ENABLED'),('swing_stamina','SOM_PARTY_STAMINA_ENABLED')]:
        anchor=f'static uint32_t mana_mac_party_{function}(uint32_t stats, uint32_t proposed)\n{{'
        txt=replace_once(txt,anchor,anchor+f'\n    const char *mode = getenv("{flag}");\n    if (mode && mode[0] == \'0\' && !mode[1]) return proposed;')
    patched=out/name
    patched.write_text(txt)
    obj=out/(name+'.o')
    cmd=commands(overlay_build,f'CMakeFiles/overlays.dir/{name}.o')[-1]
    compile_like(overlay_build,cmd,patched,obj)
    return obj

def patch_host():
    patched=out/'ios_app.m'
    subprocess.run(['python3',a.launcher,'prepare-mobile-fps','--host',host,'--output',patched],check=True)
    text=patched.read_text()
    text=replace_once(text,'static bool replayInput;', '''static bool replayInput;

static NSString *const manaSettingsKeys[] = { @"Invulnerability", @"UnlimitedMP", @"FullWeaponGauge", @"ShowFPS" };
static NSString *const manaSettingsTitles[] = { @"Invulnerability", @"Unlimited MP", @"100% Weapon Gauge", @"Show FPS" };
static BOOL manaSetting(NSUInteger index)
{
    NSNumber *value = [NSUserDefaults.standardUserDefaults objectForKey:manaSettingsKeys[index]];
    return value ? value.boolValue : index < 3;
}

static void manaApplySettings(void)
{
    setenv("SOM_RANDI_DAMAGE_CONTROL", manaSetting(0) ? "0" : "1", 0);
    setenv("SOM_PARTY_MP_ENABLED", manaSetting(1) ? "1" : "0", 0);
    setenv("SOM_PARTY_STAMINA_ENABLED", manaSetting(2) ? "1" : "0", 0);
    const char *fps = getenv("MANA_MOBILE_SHOW_FPS");
    atomic_store(&mobileFPSEnabled, fps ? strcmp(fps, "1") == 0 : manaSetting(3));
    fprintf(stderr, "Mobile modifiers: HP control=%s MP=%s gauge=%s FPS=%d\\n",
            getenv("SOM_RANDI_DAMAGE_CONTROL"), getenv("SOM_PARTY_MP_ENABLED"),
            getenv("SOM_PARTY_STAMINA_ENABLED"), atomic_load(&mobileFPSEnabled));
}

static void manaShowSettings(UIViewController *host, dispatch_block_t play)
{
    UIAlertController *dialog = [UIAlertController alertControllerWithTitle:@"Secret Of Mana HD"
        message:@"Changes take effect when you select Play." preferredStyle:UIAlertControllerStyleAlert];
    for (NSUInteger index = 0; index < 4; ++index) {
        BOOL enabled = manaSetting(index);
        NSString *title = [NSString stringWithFormat:@"%@: %@", manaSettingsTitles[index], enabled ? @"On" : @"Off"];
        [dialog addAction:[UIAlertAction actionWithTitle:title style:UIAlertActionStyleDefault handler:^(UIAlertAction *action) {
            (void)action;
            [NSUserDefaults.standardUserDefaults setBool:!enabled forKey:manaSettingsKeys[index]];
            dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 400 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^{
                manaShowSettings(host, play);
            });
        }]];
    }
    [dialog addAction:[UIAlertAction actionWithTitle:@"Play" style:UIAlertActionStyleDefault handler:^(UIAlertAction *action) {
        (void)action;
        play();
    }]];
    [host presentViewController:dialog animated:YES completion:nil];
}''')
    if not tv:
        text=replace_once(text,'    replayInput = [NSBundle.mainBundle.bundleIdentifier hasSuffix:@".qa"]'+' &&\n        getenv("MANA_IOS_QA_REPLAY") != NULL;',
                          '    replayInput = getenv("MANA_IOS_QA_REPLAY") != NULL;')
    marker='    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INTERACTIVE, 0), ^{'
    text=replace_once(text,marker,'    dispatch_block_t play = ^{\n    manaApplySettings();\n'+marker)
    text=replace_once(text,'    });\n}\n- (void)showFailure:', '''    });
    };
    if (replayInput) play();
    else dispatch_async(dispatch_get_main_queue(), ^{ manaShowSettings(self.game, play); });
}
- (void)showFailure:''')
    text=replace_once(text,'        label.text = [NSString stringWithFormat:@"%u FPS", fps];',
                      '        label.text = [NSString stringWithFormat:@"%u FPS", fps];\n'
                      '        static BOOL logged;\n'
                      '        if (!logged) { logged = YES; fprintf(stderr, "Mobile FPS overlay: %u FPS\\n", fps); }')
    patched.write_text(text)
    obj=out/'ios_app.m.o'
    compile_like(build,commands(build,'CMakeFiles/mana-diagnostic.dir/ios_app.m.o')[-1],patched,obj)
    return obj

with ThreadPoolExecutor(max_workers=3) as tasks:
    objects = list(tasks.map(patch_overlay, (26, 27, 31, 35)))
    host_obj = tasks.submit(patch_host).result()
objects.insert(2, overlay_build / 'CMakeFiles/overlays.dir/layer_28.c.o')

# Explicit objects are required here: the archives also contain weak base
# providers. Some Apple links pick the weak providers before extracting an
# archive member even when that archive contains a strong definition.
argv=shlex.split(commands(build,'mana-diagnostic')[-1])
if argv[:2] != [':', '&&'] or argv[-2:] != ['&&', ':']:
    raise ValueError("Unexpected release link command")
argv=argv[2:-2]
binary=out/'mana-diagnostic'
argv[argv.index('-o')+1]=str(binary)
argv=[str(host_obj) if x.endswith('/ios_app.m.o') else x for x in argv]
if argv.count(str(source_archive)) != 2 or argv.count(str(host_obj)) != 1:
    raise ValueError("Unexpected guest archive or host inputs")
argv[1:1]=map(str, objects)
subprocess.run(argv, cwd=build, check=True)

expected = set()
for obj in objects:
    expected.update(subprocess.check_output(['nm', '-gUj', obj], text=True).splitlines())
strong = set()
for line in subprocess.check_output(['nm', '-m', binary], text=True).splitlines():
    if re.search(r"\) external ", line):
        strong.add(line.rsplit(' ', 1)[-1])
missing = expected - strong
if missing:
    raise ValueError(f"Missing strong overlay definitions: {sorted(missing)}")
print(f"Verified {len(expected)} strong overlay definitions.")
