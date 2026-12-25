// DUME's camera: takes one photo with the Mac's own camera and saves it.
// seeing.py builds this the first time it's needed. Use: camera photo.jpg
#import <AVFoundation/AVFoundation.h>
#import <CoreImage/CoreImage.h>

static int frames = 0;          // how many pictures have arrived so far
static NSString *savePath;
static CFAbsoluteTime firstFrame = 0;

static void say(NSString *text) { fprintf(stderr, "camera: %s\n", text.UTF8String); }

@interface Taker : NSObject <AVCaptureVideoDataOutputSampleBufferDelegate>
@end

@implementation Taker
- (void)captureOutput:(AVCaptureOutput *)output didOutputSampleBuffer:(CMSampleBufferRef)sample
       fromConnection:(AVCaptureConnection *)connection {
    // Let the camera adjust to the light for a second, then keep one picture
    if (!frames++) firstFrame = CFAbsoluteTimeGetCurrent();
    if (CFAbsoluteTimeGetCurrent() - firstFrame < 1.0) return;

    CIImage *image = [CIImage imageWithCVPixelBuffer:CMSampleBufferGetImageBuffer(sample)];
    double shrink = MIN(1.0, 1024.0 / image.extent.size.width);
    image = [image imageByApplyingTransform:CGAffineTransformMakeScale(shrink, shrink)];
    CGColorSpaceRef colours = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    NSError *problem = nil;
    BOOL saved = [[CIContext context] writeJPEGRepresentationOfImage:image
                                                               toURL:[NSURL fileURLWithPath:savePath]
                                                          colorSpace:colours options:@{} error:&problem];
    if (!saved) say([NSString stringWithFormat:@"could not save: %@", problem.localizedDescription]);
    exit(saved ? 0 : 5);
}
@end

int main(int count, char **words) {
    @autoreleasepool {
        if (count < 2) return 1;
        savePath = @(words[1]);

        // Ask for permission, and wait for your answer
        if ([AVCaptureDevice authorizationStatusForMediaType:AVMediaTypeVideo] == AVAuthorizationStatusNotDetermined) {
            dispatch_semaphore_t answered = dispatch_semaphore_create(0);
            [AVCaptureDevice requestAccessForMediaType:AVMediaTypeVideo
                                     completionHandler:^(BOOL yes) { dispatch_semaphore_signal(answered); }];
            dispatch_semaphore_wait(answered, dispatch_time(DISPATCH_TIME_NOW, 60 * NSEC_PER_SEC));
        }
        long allowed = [AVCaptureDevice authorizationStatusForMediaType:AVMediaTypeVideo];
        if (allowed != AVAuthorizationStatusAuthorized) {
            say([NSString stringWithFormat:@"not allowed (%ld)", allowed]);
            return 2;
        }

        // Use the built-in camera if there is one
        AVCaptureDevice *camera = [AVCaptureDevice defaultDeviceWithDeviceType:AVCaptureDeviceTypeBuiltInWideAngleCamera
                                                                     mediaType:AVMediaTypeVideo
                                                                      position:AVCaptureDevicePositionUnspecified];
        if (!camera) camera = [AVCaptureDevice defaultDeviceWithMediaType:AVMediaTypeVideo];
        NSError *problem = nil;
        AVCaptureDeviceInput *input = camera ? [AVCaptureDeviceInput deviceInputWithDevice:camera error:&problem] : nil;
        if (!input) {
            say([NSString stringWithFormat:@"no camera: %@", problem.localizedDescription ?: @"none found"]);
            return 3;
        }

        AVCaptureSession *session = [AVCaptureSession new];
        AVCaptureVideoDataOutput *output = [AVCaptureVideoDataOutput new];
        output.videoSettings = @{(id)kCVPixelBufferPixelFormatTypeKey: @(kCVPixelFormatType_32BGRA)};
        Taker *taker = [Taker new];
        [output setSampleBufferDelegate:taker queue:dispatch_queue_create("photo", DISPATCH_QUEUE_SERIAL)];
        if ([session canSetSessionPreset:AVCaptureSessionPreset1280x720])
            session.sessionPreset = AVCaptureSessionPreset1280x720;
        [session addInput:input];
        [session addOutput:output];
        [NSNotificationCenter.defaultCenter addObserverForName:AVCaptureSessionRuntimeErrorNotification
            object:session queue:nil usingBlock:^(NSNotification *note) {
                say([NSString stringWithFormat:@"stopped: %@", note.userInfo[AVCaptureSessionErrorKey]]);
            }];
        [session startRunning];

        // Taker ends the program when it has a photo. If it takes too long, give up.
        [NSRunLoop.currentRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:10]];
        say([NSString stringWithFormat:@"no photo after 10 seconds (running %d, pictures %d, camera %@)",
             session.running, frames, camera.localizedName]);
        [session stopRunning];
        return 4;
    }
}
