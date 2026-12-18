#import <AppKit/AppKit.h>
#include <fcntl.h>
#include <unistd.h>

static int launch_error(NSString *message)
{
    [NSApplication sharedApplication];
    NSAlert *alert = [NSAlert new];
    alert.messageText = @"Secret of Mana could not start";
    alert.informativeText = message;
    [alert runModal];
    return 1;
}

int main(void)
{
    @autoreleasepool {
        NSBundle *bundle = NSBundle.mainBundle;
        NSUserDefaults *preferences = NSUserDefaults.standardUserDefaults;
        NSApplication *application = NSApplication.sharedApplication;
        [application setActivationPolicy:NSApplicationActivationPolicyRegular];
        [application activateIgnoringOtherApps:YES];
        NSString *source = [preferences stringForKey:@"ImportedApp"];
        if (!source || [NSProcessInfo.processInfo.arguments containsObject:@"--import"]) {
            NSOpenPanel *picker = [NSOpenPanel openPanel];
            picker.message = @"Select your locally built Secret of Mana 25725 app.";
            picker.canChooseFiles = YES;
            picker.canChooseDirectories = NO;
            if ([picker runModal] != NSModalResponseOK) return 0;
            source = picker.URL.path;
        }
        NSBundle *imported = [NSBundle bundleWithPath:source];
        if (![[imported objectForInfoDictionaryKey:@"CFBundleVersion"] isEqual:@"25725"])
            return launch_error(@"Choose the compatible Secret of Mana build 25725. Use --import to select a different app.");
        NSURL *resources = imported.resourceURL;
        NSURL *configuration = [resources URLByAppendingPathComponent:@"Boot.plist"];
        NSDictionary *boot = [NSDictionary dictionaryWithContentsOfURL:configuration];
        NSFileManager *files = NSFileManager.defaultManager;
        NSURL *support = [[files URLsForDirectory:NSApplicationSupportDirectory
                                        inDomains:NSUserDomainMask].firstObject
                          URLByAppendingPathComponent:@"SecretOfMana Modifiers" isDirectory:YES];
        NSString *saveOverride = NSProcessInfo.processInfo.environment[@"MANA_MAC_TEST_SUPPORT"];
        if (saveOverride.length && [saveOverride isAbsolutePath])
            support = [NSURL fileURLWithPath:saveOverride isDirectory:YES];
        NSError *error = nil;
        if (!boot || !support ||
            ![files createDirectoryAtURL:support withIntermediateDirectories:YES
                             attributes:@{NSFilePosixPermissions: @0700} error:&error])
            return launch_error(error.localizedDescription ?: @"The bundle is missing Boot.plist.");

        NSURL *engine = [bundle.executableURL.URLByDeletingLastPathComponent
                         URLByAppendingPathComponent:@"mana-runtime"];
        NSArray<NSString *> *arguments = boot[@"Arguments"];
        if (arguments.count != 10 || ![files isExecutableFileAtPath:engine.path])
            return launch_error(@"The native runtime is missing from the bundle.");

        NSMutableArray<NSString *> *paths = [NSMutableArray arrayWithObject:engine.path];
        for (NSString *relative in arguments) {
            NSString *path = [resources URLByAppendingPathComponent:relative].path;
            if (![files isReadableFileAtPath:path])
                return launch_error([@"Missing runtime input: " stringByAppendingString:relative]);
            [paths addObject:path];
        }
        [preferences setObject:source forKey:@"ImportedApp"];
        NSDictionary<NSString *, NSString *> *assets = boot[@"Assets"];
        for (NSString *name in assets)
            setenv(name.UTF8String,
                   [resources URLByAppendingPathComponent:assets[name]].fileSystemRepresentation, 1);
        for (NSString *name in @[@"INTERACTIVE", @"DISPLAY_YIELD", @"COMPLETE_SCENE", @"OPEN_SCENE",
                                 @"DISABLE_NETWORK"])
            setenv([[@"MANA_DIAGNOSTIC_" stringByAppendingString:name] UTF8String], "1", 1);
        // The scene owner still materializes pinned surfaces at guest CPU dependencies.
        setenv("MANA_DIAGNOSTIC_DEFER_DEPTH", "1", 0);
        NSDictionary<NSString *, NSString *> *sceneDefaults = boot[@"MetalSceneDefaults"];
        for (NSString *name in sceneDefaults) {
            if ([name hasPrefix:@"MANA_DIAGNOSTIC_"])
                setenv(name.UTF8String, sceneDefaults[name].UTF8String, 0);
        }
        // Select gameplay D-pad axes once the supported guest has a live player.
        setenv("MANA_DIAGNOSTIC_GAMEPLAY",
               "8180c714:ffffffff:0:8180c740:40:20:0.5:108:1300:1", 0);
        setenv("VITARECOMP_STRICT_MEMORY", "1", 1);
        setenv("MANA_DIAGNOSTIC_SAVEDATA_ROOT", support.fileSystemRepresentation, 1);
        if (!saveOverride.length) {
            NSApplication *app = NSApplication.sharedApplication;
            [app setActivationPolicy:NSApplicationActivationPolicyRegular];
            [app activateIgnoringOtherApps:YES];
            NSUserDefaults *settings = NSUserDefaults.standardUserDefaults;
            BOOL hasFPSOverlay = [[bundle objectForInfoDictionaryKey:@"ManaHasFPSOverlay"] boolValue];
            NSArray *keys = @[@"Invulnerability", @"UnlimitedMP", @"FullWeaponGauge", @"ShowFPS"];
            NSArray *titles = @[@"Invulnerability", @"Unlimited MP", @"Keep weapon gauge at 100%", @"Show FPS"];
            NSStackView *options = [NSStackView stackViewWithViews:@[]];
            options.orientation = NSUserInterfaceLayoutOrientationVertical;
            options.alignment = NSLayoutAttributeLeading;
            options.spacing = 8;
            [options setFrameSize:NSMakeSize(270, hasFPSOverlay ? 116 : 90)];
            NSMutableArray<NSButton *> *switches = [NSMutableArray array];
            for (NSUInteger i = 0; i < (hasFPSOverlay ? keys.count : 3); ++i) {
                NSButton *toggle = [NSButton checkboxWithTitle:titles[i] target:nil action:NULL];
                NSNumber *saved = [settings objectForKey:keys[i]];
                BOOL enabled = saved ? saved.boolValue : i < 3;
                toggle.state = enabled ? NSControlStateValueOn : NSControlStateValueOff;
                [options addArrangedSubview:toggle];
                [switches addObject:toggle];
            }
            NSAlert *alert = [NSAlert new];
            alert.messageText = @"Secret of Mana";
            NSString *version = [bundle objectForInfoDictionaryKey:@"CFBundleVersion"];
            alert.informativeText = [NSString stringWithFormat:@"Modifier build %@. Settings take effect when you start the game.", version];
            alert.accessoryView = options;
            [alert addButtonWithTitle:@"Play"];
            [alert addButtonWithTitle:@"Cancel"];
            if ([alert runModal] != NSAlertFirstButtonReturn) return 0;
            for (NSUInteger i = 0; i < keys.count; ++i)
                [settings setBool:switches[i].state == NSControlStateValueOn forKey:keys[i]];
            setenv("SOM_RANDI_DAMAGE_CONTROL", switches[0].state == NSControlStateValueOn ? "0" : "1", 1);
            setenv("SOM_PARTY_MP_ENABLED", switches[1].state == NSControlStateValueOn ? "1" : "0", 1);
            setenv("SOM_PARTY_STAMINA_ENABLED", switches[2].state == NSControlStateValueOn ? "1" : "0", 1);
            if (hasFPSOverlay)
                setenv("MANA_MAC_SHOW_FPS", switches[3].state == NSControlStateValueOn ? "1" : "0", 1);
        }
        NSURL *log = [support URLByAppendingPathComponent:@"launch.log"];
        int fd = open(log.fileSystemRepresentation, O_WRONLY | O_CREAT | O_TRUNC | O_NOFOLLOW, 0600);
        if (fd >= 0) {
            dup2(fd, STDOUT_FILENO);
            dup2(fd, STDERR_FILENO);
            if (fd > STDERR_FILENO) close(fd);
        }
        if (chdir(support.fileSystemRepresentation))
            return launch_error(@"Could not open the writable support folder.");

        char *argv[12] = {0};
        for (NSUInteger i = 0; i < paths.count; ++i)
            argv[i] = (char *)paths[i].fileSystemRepresentation;
        execv(argv[0], argv);
        return launch_error(@"Could not execute the native ARM64 runtime.");
    }
}
