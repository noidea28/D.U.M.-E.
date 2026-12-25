// Reads events from Apple's Calendar app. It can only look: nothing here adds,
// changes or deletes an event. Use: events START END (seconds since 1970)
#import <EventKit/EventKit.h>

static NSArray *describe(NSArray<EKEvent *> *events) {
    // Keep only what DUME needs to read out
    NSMutableArray *list = [NSMutableArray new];
    for (EKEvent *event in [events sortedArrayUsingSelector:@selector(compareStartDateWithEvent:)]) {
        if (event.status == EKEventStatusCanceled) continue;
        [list addObject:@{@"title": event.title ?: @"Untitled",
                          @"start": @(event.startDate.timeIntervalSince1970),
                          @"end": @(event.endDate.timeIntervalSince1970),
                          @"all_day": @(event.allDay),
                          @"place": event.location ?: @""}];
    }
    return list;
}

int main(int count, char **words) {
    @autoreleasepool {
        if (count < 3) return 1;
        EKEventStore *store = [EKEventStore new];

        // Ask for permission, and wait for your answer
        if ([EKEventStore authorizationStatusForEntityType:EKEntityTypeEvent] == EKAuthorizationStatusNotDetermined) {
            dispatch_semaphore_t answered = dispatch_semaphore_create(0);
            [store requestFullAccessToEventsWithCompletion:^(BOOL yes, NSError *problem) {
                dispatch_semaphore_signal(answered);
            }];
            dispatch_semaphore_wait(answered, dispatch_time(DISPATCH_TIME_NOW, 60 * NSEC_PER_SEC));
            store = [EKEventStore new];
        }
        long allowed = [EKEventStore authorizationStatusForEntityType:EKEntityTypeEvent];
        if (allowed != EKAuthorizationStatusFullAccess) {
            fprintf(stderr, "not allowed (%ld)\n", allowed);
            return 2;
        }

        NSPredicate *dates = [store predicateForEventsWithStartDate:[NSDate dateWithTimeIntervalSince1970:atof(words[1])]
                                                            endDate:[NSDate dateWithTimeIntervalSince1970:atof(words[2])]
                                                          calendars:nil];
        NSData *text = [NSJSONSerialization dataWithJSONObject:describe([store eventsMatchingPredicate:dates])
                                                       options:0 error:nil];
        fwrite(text.bytes, 1, text.length, stdout);
        return 0;
    }
}
