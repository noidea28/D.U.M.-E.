// Takes a picture of the front window, and reads the words in it with Apple's own
// text reader. screen.py runs this only when you ask. Use: screen picture.png
#import <Carbon/Carbon.h>
#import <Cocoa/Cocoa.h>
#import <Vision/Vision.h>

static NSString *readWords(NSString *path) {
    // Everything happens on this Mac. Lines come back from top to bottom.
    VNRecognizeTextRequest *request = [VNRecognizeTextRequest new];
    request.recognitionLevel = VNRequestTextRecognitionLevelAccurate;
    request.usesLanguageCorrection = NO;  // so that code and names stay exactly as they are
    VNImageRequestHandler *reader = [[VNImageRequestHandler alloc] initWithURL:[NSURL fileURLWithPath:path] options:@{}];
    if (![reader performRequests:@[request] error:nil]) return @"";
    NSMutableArray *lines = [NSMutableArray new];
    for (VNRecognizedTextObservation *line in request.results) {
        NSString *words = [line topCandidates:1].firstObject.string;
        if (words) [lines addObject:words];
    }
    return [lines componentsJoinedByString:@"\n"];
}

static void reply(NSDictionary *message) {
    NSData *text = [NSJSONSerialization dataWithJSONObject:message options:0 error:nil];
    fwrite(text.bytes, 1, text.length, stdout);
}

int main(int count, char **words) {
    @autoreleasepool {
        if (count < 2) return 1;
        NSString *path = @(words[1]);

        // Never look while a password is being typed
        if (IsSecureEventInputEnabled()) {
            reply(@{@"problem": @"password"});
            return 0;
        }
        if (!CGPreflightScreenCaptureAccess()) {
            CGRequestScreenCaptureAccess();  // macOS shows its own message
            reply(@{@"problem": @"not allowed"});
            return 0;
        }

        // Find the front app's top window
        NSRunningApplication *app = NSWorkspace.sharedWorkspace.frontmostApplication;
        NSArray *windows = CFBridgingRelease(CGWindowListCopyWindowInfo(
            kCGWindowListOptionOnScreenOnly | kCGWindowListExcludeDesktopElements, kCGNullWindowID));
        NSNumber *number = nil;
        NSString *title = @"";
        for (NSDictionary *window in windows) {
            NSDictionary *box = window[(id)kCGWindowBounds];
            if ([window[(id)kCGWindowOwnerPID] intValue] == app.processIdentifier &&
                [window[(id)kCGWindowLayer] intValue] == 0 &&
                [box[@"Width"] intValue] > 100 && [box[@"Height"] intValue] > 80) {
                number = window[(id)kCGWindowNumber];
                title = window[(id)kCGWindowName] ?: @"";
                break;
            }
        }
        NSString *name = app.localizedName ?: @"";
        if (!number) {
            reply(@{@"problem": @"no window", @"app": name});
            return 0;
        }

        // screen.py gives a list of apps that must never be looked at
        for (int i = 2; i < count; i++)
            if ([name.lowercaseString containsString:@(words[i])] || [title.lowercaseString containsString:@(words[i])]) {
                reply(@{@"problem": @"private", @"app": name});
                return 0;
            }

        NSTask *camera = [NSTask new];
        camera.executableURL = [NSURL fileURLWithPath:@"/usr/sbin/screencapture"];
        camera.arguments = @[@"-x", @"-o", [@"-l" stringByAppendingString:number.stringValue], path];
        [camera launchAndReturnError:nil];
        [camera waitUntilExit];
        if (![NSFileManager.defaultManager fileExistsAtPath:path]) {
            reply(@{@"problem": @"no picture", @"app": name});
            return 0;
        }
        reply(@{@"app": name, @"title": title, @"text": readWords(path)});
    }
    return 0;
}
