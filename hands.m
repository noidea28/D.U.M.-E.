// Pilot's hands: reads the buttons in the front window, then clicks and types.
// pilot.py starts this only while Pilot is on, and sends it one command per line.
// It stops for good as soon as you press Esc twice or move the mouse yourself.
#import <ApplicationServices/ApplicationServices.h>
#import <Carbon/Carbon.h>
#import <Cocoa/Cocoa.h>

static const int64_t OURS = 0xD00E;   // marks our own clicks, so we can tell them from yours
static BOOL stopped = NO;
static pid_t lookedAt = 0;            // the app we last looked at
static NSMutableArray *things;        // what we found in its window
static CGEventSourceRef source;

static void reply(NSDictionary *message) {
    NSData *text = [NSJSONSerialization dataWithJSONObject:message options:0 error:nil];
    fwrite(text.bytes, 1, text.length, stdout);
    fputc('\n', stdout);
    fflush(stdout);
}

static void stopNow(NSString *why) {
    if (stopped) return;
    stopped = YES;
    reply(@{@"event": @"stopped", @"why": why});
}

// ---- Watching for you to take over ----

static CGEventRef watch(CGEventTapProxy proxy, CGEventType type, CGEventRef event, void *info) {
    static double moved = 0;
    static CFAbsoluteTime lastMove = 0, lastEscape = 0;
    if (type == kCGEventTapDisabledByTimeout || type == kCGEventTapDisabledByUserInput) {
        CGEventTapEnable(*(CFMachPortRef *)info, true);
        return event;
    }
    if (CGEventGetIntegerValueField(event, kCGEventSourceUserData) == OURS) return event;
    CFAbsoluteTime now = CFAbsoluteTimeGetCurrent();
    if (type == kCGEventKeyDown) {
        if (CGEventGetIntegerValueField(event, kCGKeyboardEventKeycode) == kVK_Escape) {
            if (now - lastEscape < 1.0) stopNow(@"you pressed Esc twice");
            lastEscape = now;
        }
    } else {
        // Small bumps don't count, but a real movement does
        if (now - lastMove > 0.5) moved = 0;
        lastMove = now;
        moved += hypot(CGEventGetDoubleValueField(event, kCGMouseEventDeltaX),
                       CGEventGetDoubleValueField(event, kCGMouseEventDeltaY));
        if (moved > 40) stopNow(@"you moved the mouse");
    }
    return event;
}

// ---- Seeing ----

static id get(AXUIElementRef thing, CFStringRef what) {
    CFTypeRef value = NULL;
    return AXUIElementCopyAttributeValue(thing, what, &value) == kAXErrorSuccess ? CFBridgingRelease(value) : nil;
}

static NSString *words(id value) {
    if ([value isKindOfClass:NSNumber.class]) value = [value stringValue];
    if (![value isKindOfClass:NSString.class]) return @"";
    NSString *text = [[value componentsSeparatedByCharactersInSet:NSCharacterSet.newlineCharacterSet]
                      componentsJoinedByString:@" "];
    return text.length > 120 ? [[text substringToIndex:120] stringByAppendingString:@"..."] : text;
}

static BOOL isPassword(AXUIElementRef thing) {
    return [get(thing, kAXSubroleAttribute) isEqual:(__bridge id)kAXSecureTextFieldSubrole];
}

static void explore(AXUIElementRef thing, int depth, int *visited) {
    if (depth > 30 || ++*visited > 2500 || things.count >= 150 || stopped) return;
    static NSDictionary *kinds;
    if (!kinds) kinds = @{@"AXButton": @"button", @"AXCheckBox": @"checkbox", @"AXRadioButton": @"option",
        @"AXPopUpButton": @"menu button", @"AXMenuButton": @"menu button", @"AXTextField": @"text box",
        @"AXTextArea": @"text box", @"AXComboBox": @"text box", @"AXLink": @"link", @"AXStaticText": @"text",
        @"AXSlider": @"slider", @"AXMenuItem": @"menu item", @"AXRow": @"row"};
    NSString *kind = kinds[get(thing, kAXRoleAttribute) ?: @""];
    if (kind) {
        BOOL secret = isPassword(thing);
        NSString *value = secret ? @"" : words(get(thing, kAXValueAttribute));
        NSString *name = words(get(thing, kAXDescriptionAttribute));
        if (!name.length) name = words(get(thing, kAXTitleAttribute));
        if (!name.length) name = words(get(thing, kAXHelpAttribute));
        if (!name.length && [kind isEqual:@"text"]) { name = value; value = @""; }
        CGPoint corner = CGPointZero;
        CGSize size = CGSizeZero;
        id position = get(thing, kAXPositionAttribute), area = get(thing, kAXSizeAttribute);
        if (position) AXValueGetValue((__bridge AXValueRef)position, kAXValueTypeCGPoint, &corner);
        if (area) AXValueGetValue((__bridge AXValueRef)area, kAXValueTypeCGSize, &size);
        if (size.width > 1 && size.height > 1 && (name.length || value.length || [kind isEqual:@"text box"]))
            [things addObject:@{@"thing": (__bridge id)thing, @"kind": secret ? @"password box" : kind,
                                @"name": name, @"value": value,
                                @"box": @[@(corner.x), @(corner.y), @(size.width), @(size.height)],
                                @"x": @(corner.x + size.width / 2), @"y": @(corner.y + size.height / 2)}];
    }
    for (id child in get(thing, kAXChildrenAttribute)) explore((__bridge AXUIElementRef)child, depth + 1, visited);
}

static void look(void) {
    NSRunningApplication *app = NSWorkspace.sharedWorkspace.frontmostApplication;
    lookedAt = app.processIdentifier;
    things = [NSMutableArray new];
    AXUIElementRef front = AXUIElementCreateApplication(lookedAt);
    AXUIElementSetMessagingTimeout(front, 2);
    id window = get(front, kAXFocusedWindowAttribute) ?: get(front, kAXMainWindowAttribute);
    int visited = 0;
    if (window) explore((__bridge AXUIElementRef)window, 0, &visited);
    NSMutableArray *list = [NSMutableArray new];
    for (NSDictionary *t in things)
        [list addObject:@{@"kind": t[@"kind"], @"name": t[@"name"], @"value": t[@"value"], @"box": t[@"box"]}];
    reply(@{@"app": app.localizedName ?: @"", @"window": window ? words(get((__bridge AXUIElementRef)window, kAXTitleAttribute)) : @"",
            @"things": list});
    CFRelease(front);
}

// ---- Seeing a web page ----

static AXUIElementRef findPage(AXUIElementRef thing, int depth) {
    // The part of a browser window that shows the website, without the address bar or tabs
    if (depth > 14) return NULL;
    if ([get(thing, kAXRoleAttribute) isEqual:@"AXWebArea"]) return (AXUIElementRef)CFRetain(thing);
    for (id child in get(thing, kAXChildrenAttribute)) {
        AXUIElementRef found = findPage((__bridge AXUIElementRef)child, depth + 1);
        if (found) return found;
    }
    return NULL;
}

static AXUIElementRef frontPage(CGRect *frame) {
    AXUIElementRef front = AXUIElementCreateApplication(lookedAt);
    AXUIElementSetMessagingTimeout(front, 3);
    id window = get(front, kAXFocusedWindowAttribute) ?: get(front, kAXMainWindowAttribute);
    CFRelease(front);
    if (!window) return NULL;
    if (frame) {
        id corner = get((__bridge AXUIElementRef)window, kAXPositionAttribute);
        id area = get((__bridge AXUIElementRef)window, kAXSizeAttribute);
        if (corner) AXValueGetValue((__bridge AXValueRef)corner, kAXValueTypeCGPoint, &frame->origin);
        if (area) AXValueGetValue((__bridge AXValueRef)area, kAXValueTypeCGSize, &frame->size);
    }
    return findPage((__bridge AXUIElementRef)window, 0);
}

static NSString *address(id value) {
    if ([value isKindOfClass:NSURL.class]) return [value absoluteString];
    return [value isKindOfClass:NSString.class] ? value : @"";
}

static BOOL stillOn(NSString *site) {
    // Is the front page really on this website, right now?
    AXUIElementRef page = frontPage(NULL);
    if (!page) return NO;
    NSURL *url = [NSURL URLWithString:address(get(page, kAXURLAttribute))];
    CFRelease(page);
    NSString *host = url.host.lowercaseString ?: @"";
    return [url.scheme isEqual:@"https"] && ([host isEqual:site] || [host isEqual:[@"www." stringByAppendingString:site]]);
}

static void explorePage(AXUIElementRef thing, CGRect frame, int depth, int *visited) {
    if (depth > 60 || ++*visited > 9000 || things.count >= 220 || stopped) return;

    // Asking for everything at once is much faster on a big page
    NSArray *wanted = @[(id)kAXRoleAttribute, (id)kAXDescriptionAttribute, (id)kAXTitleAttribute,
                        (id)kAXPositionAttribute, (id)kAXSizeAttribute, (id)kAXURLAttribute, (id)kAXChildrenAttribute];
    CFArrayRef answer = NULL;
    if (AXUIElementCopyMultipleAttributeValues(thing, (__bridge CFArrayRef)wanted, 0, &answer) != kAXErrorSuccess) return;
    NSArray *values = CFBridgingRelease(answer);
    BOOL link = [values[0] isEqual:@"AXLink"], button = [values[0] isEqual:@"AXButton"];
    if (link || button) {
        NSString *name = words(values[1]);
        if (!name.length) name = words(values[2]);
        CGPoint corner = CGPointZero;
        CGSize size = CGSizeZero;
        if (CFGetTypeID((__bridge CFTypeRef)values[3]) == AXValueGetTypeID())
            AXValueGetValue((__bridge AXValueRef)values[3], kAXValueTypeCGPoint, &corner);
        if (CFGetTypeID((__bridge CFTypeRef)values[4]) == AXValueGetTypeID())
            AXValueGetValue((__bridge AXValueRef)values[4], kAXValueTypeCGSize, &size);
        CGPoint middle = CGPointMake(corner.x + size.width / 2, corner.y + size.height / 2);
        if (name.length && size.width > 1 && size.height > 1 && CGRectContainsPoint(frame, middle))
            [things addObject:@{@"thing": (__bridge id)thing, @"kind": link ? @"link" : @"button", @"name": name,
                                @"value": link ? address(values[5]) : @"",
                                @"box": @[@(corner.x), @(corner.y), @(size.width), @(size.height)],
                                @"x": @(middle.x), @"y": @(middle.y)}];
    }
    if ([values[6] isKindOfClass:NSArray.class])
        for (id child in values[6]) explorePage((__bridge AXUIElementRef)child, frame, depth + 1, visited);
}

static void lookAtPage(void) {
    NSRunningApplication *app = NSWorkspace.sharedWorkspace.frontmostApplication;
    lookedAt = app.processIdentifier;
    things = [NSMutableArray new];
    CGRect frame = CGRectZero;
    AXUIElementRef page = frontPage(&frame);
    NSString *url = page ? address(get(page, kAXURLAttribute)) : @"";
    int visited = 0;
    if (page) {
        explorePage(page, frame, 0, &visited);
        CFRelease(page);
    }
    NSMutableArray *list = [NSMutableArray new];
    for (NSDictionary *t in things)
        [list addObject:@{@"kind": t[@"kind"], @"name": t[@"name"], @"value": t[@"value"], @"box": t[@"box"]}];
    reply(@{@"app": app.localizedName ?: @"", @"url": url, @"things": list});
}

// ---- Doing ----

static void post(CGEventRef event) {
    CGEventSetIntegerValueField(event, kCGEventSourceUserData, OURS);
    CGEventPost(kCGHIDEventTap, event);
    CFRelease(event);
}

static void pauseFor(double seconds) {
    // Keep watching for you while we wait
    CFRunLoopRunInMode(kCFRunLoopDefaultMode, seconds, false);
}

static NSString *click(int number) {
    if (number < 1 || number > (int)things.count) return @"there is no such number";
    NSDictionary *thing = things[number - 1];
    AXUIElementRef element = (__bridge AXUIElementRef)thing[@"thing"];

    // Most things can be pressed or selected directly, so your own mouse stays where it is
    if ([thing[@"kind"] isEqual:@"text box"]) {
        AXUIElementSetAttributeValue(element, kAXFocusedAttribute, kCFBooleanTrue);
        if ([get(element, kAXFocusedAttribute) boolValue]) return nil;
    } else if (AXUIElementPerformAction(element, kAXPressAction) == kAXErrorSuccess) return nil;

    // Otherwise, glide the mouse there and click
    CGEventRef now = CGEventCreate(NULL);
    CGPoint from = CGEventGetLocation(now), to = {[thing[@"x"] doubleValue], [thing[@"y"] doubleValue]};
    CFRelease(now);
    for (int i = 1; i <= 15 && !stopped; i++) {
        double part = i / 15.0;
        part = part * part * (3 - 2 * part);
        post(CGEventCreateMouseEvent(source, kCGEventMouseMoved,
             CGPointMake(from.x + (to.x - from.x) * part, from.y + (to.y - from.y) * part), 0));
        pauseFor(0.02);
    }
    if (stopped) return @"stopped";

    post(CGEventCreateMouseEvent(source, kCGEventLeftMouseDown, to, kCGMouseButtonLeft));
    pauseFor(0.05);
    post(CGEventCreateMouseEvent(source, kCGEventLeftMouseUp, to, kCGMouseButtonLeft));
    return nil;
}

static NSString *typeWords(NSString *text) {
    // Never type into a password box
    AXUIElementRef app = AXUIElementCreateApplication(lookedAt);
    id focused = get(app, kAXFocusedUIElementAttribute);
    CFRelease(app);
    if (IsSecureEventInputEnabled() || (focused && isPassword((__bridge AXUIElementRef)focused)))
        return @"that is a password box, and Pilot never types in those";
    for (NSUInteger i = 0; i < text.length && !stopped; i++) {
        NSRange range = [text rangeOfComposedCharacterSequenceAtIndex:i];
        UniChar letters[16];
        if (range.length > 16) continue;
        [text getCharacters:letters range:range];
        BOOL enter = letters[0] == '\n';
        for (int down = 1; down >= 0; down--) {
            CGEventRef key = CGEventCreateKeyboardEvent(source, enter ? kVK_Return : 0, down);
            if (!enter) CGEventKeyboardSetUnicodeString(key, range.length, letters);
            CGEventSetFlags(key, 0);
            post(key);
        }
        pauseFor(0.015);
        i = NSMaxRange(range) - 1;
    }
    return stopped ? @"stopped" : nil;
}

static NSString *pressKey(int code, BOOL command) {
    for (int down = 1; down >= 0; down--) {
        CGEventRef key = CGEventCreateKeyboardEvent(source, code, down);
        CGEventSetFlags(key, command ? kCGEventFlagMaskCommand : 0);
        post(key);
        pauseFor(0.03);
    }
    return nil;
}

static void obey(NSDictionary *command) {
    NSString *what = command[@"do"];
    if (stopped) return reply(@{@"problem": @"stopped"});
    if ([what isEqual:@"look"]) return look();
    if ([what isEqual:@"look at page"]) return lookAtPage();

    // Only act on the app we last looked at. If another one came forward, look again first.
    if (NSWorkspace.sharedWorkspace.frontmostApplication.processIdentifier != lookedAt)
        return reply(@{@"problem": @"a different app came to the front"});

    // In a browser, check the website again right before every single step
    NSString *site = command[@"site"];
    if (site && !stillOn(site)) return reply(@{@"problem": @"the page isn't on that website any more"});
    if (site && [what isEqual:@"key"]) {
        AXUIElementRef front = AXUIElementCreateApplication(lookedAt);
        id focused = get(front, kAXFocusedUIElementAttribute);
        CFRelease(front);
        NSString *role = focused ? get((__bridge AXUIElementRef)focused, kAXRoleAttribute) : @"";
        if ([role isEqual:@"AXTextField"] || [role isEqual:@"AXTextArea"])
            return reply(@{@"problem": @"a text box is selected"});
    }
    NSString *problem = @"unknown command";
    if ([what isEqual:@"click"]) problem = click([command[@"number"] intValue]);
    else if ([what isEqual:@"type"]) problem = typeWords(command[@"text"]);
    else if ([what isEqual:@"key"]) problem = pressKey([command[@"code"] intValue], [command[@"command"] boolValue]);
    else if ([what isEqual:@"scroll"]) {
        post(CGEventCreateScrollWheelEvent(source, kCGScrollEventUnitLine, 1, [command[@"lines"] intValue]));
        problem = nil;
    }
    reply(problem ? @{@"problem": problem} : @{@"ok": @YES});
}

int main(void) {
    @autoreleasepool {
        // Ask for the Accessibility permission. macOS shows its own message the first time.
        NSDictionary *ask = @{(__bridge id)kAXTrustedCheckOptionPrompt: @YES};
        if (!AXIsProcessTrustedWithOptions((__bridge CFDictionaryRef)ask)) {
            reply(@{@"event": @"not allowed"});
            return 2;
        }
        source = CGEventSourceCreate(kCGEventSourceStatePrivate);

        // Without a way for you to stop it, Pilot must not run at all
        static CFMachPortRef tap;
        CGEventMask mask = CGEventMaskBit(kCGEventKeyDown) | CGEventMaskBit(kCGEventMouseMoved) |
                           CGEventMaskBit(kCGEventLeftMouseDragged);
        tap = CGEventTapCreate(kCGHIDEventTap, kCGHeadInsertEventTap, kCGEventTapOptionDefault, mask, watch, &tap);
        if (!tap) {
            reply(@{@"event": @"not allowed"});
            return 2;
        }
        CFRunLoopAddSource(CFRunLoopGetMain(), CFMachPortCreateRunLoopSource(NULL, tap, 0), kCFRunLoopCommonModes);

        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            char *line = NULL;
            size_t space = 0;
            while (getline(&line, &space, stdin) > 0) {
                NSData *text = [NSData dataWithBytes:line length:strlen(line)];
                NSDictionary *command = [NSJSONSerialization JSONObjectWithData:text options:0 error:nil];
                dispatch_sync(dispatch_get_main_queue(), ^{ obey(command ?: @{}); });
            }
            exit(0);  // Pilot was switched off, or DUME closed
        });
        reply(@{@"event": @"ready"});
        [NSRunLoop.mainRunLoop run];
    }
    return 0;
}
