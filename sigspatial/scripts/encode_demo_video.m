// Encode data-driven PNG scenes plus per-scene narration into an H.264 MP4.

#import <AVFoundation/AVFoundation.h>
#import <CoreGraphics/CoreGraphics.h>
#import <CoreMedia/CoreMedia.h>
#import <CoreVideo/CoreVideo.h>
#import <Foundation/Foundation.h>
#import <ImageIO/ImageIO.h>
#import <math.h>
#import <unistd.h>

static void fail(NSString *message) {
    fprintf(stderr, "ERROR: %s\n", message.UTF8String);
    exit(1);
}

static void removeIfPresent(NSURL *url) {
    NSFileManager *manager = NSFileManager.defaultManager;
    if ([manager fileExistsAtPath:url.path]) {
        NSError *error = nil;
        if (![manager removeItemAtURL:url error:&error]) {
            fail([NSString stringWithFormat:@"Could not replace %@: %@", url.path, error]);
        }
    }
}

static CGImageRef loadImage(NSString *path) {
    NSURL *url = [NSURL fileURLWithPath:path];
    CGImageSourceRef source = CGImageSourceCreateWithURL((__bridge CFURLRef)url, NULL);
    if (!source) fail([NSString stringWithFormat:@"Could not read image: %@", path]);
    CGImageRef image = CGImageSourceCreateImageAtIndex(source, 0, NULL);
    CFRelease(source);
    if (!image) fail([NSString stringWithFormat:@"Could not decode image: %@", path]);
    return image;
}

static CVPixelBufferRef makePixelBuffer(CGImageRef image, size_t width, size_t height) {
    NSDictionary *attributes = @{
        (NSString *)kCVPixelBufferCGImageCompatibilityKey: @YES,
        (NSString *)kCVPixelBufferCGBitmapContextCompatibilityKey: @YES,
        (NSString *)kCVPixelBufferIOSurfacePropertiesKey: @{},
    };
    CVPixelBufferRef buffer = NULL;
    CVReturn result = CVPixelBufferCreate(
        kCFAllocatorDefault,
        width,
        height,
        kCVPixelFormatType_32BGRA,
        (__bridge CFDictionaryRef)attributes,
        &buffer
    );
    if (result != kCVReturnSuccess || !buffer) fail(@"Could not allocate video pixel buffer");
    CVPixelBufferLockBaseAddress(buffer, 0);
    CGColorSpaceRef colorSpace = CGColorSpaceCreateDeviceRGB();
    CGContextRef context = CGBitmapContextCreate(
        CVPixelBufferGetBaseAddress(buffer),
        width,
        height,
        8,
        CVPixelBufferGetBytesPerRow(buffer),
        colorSpace,
        kCGImageAlphaPremultipliedFirst | kCGBitmapByteOrder32Little
    );
    CGColorSpaceRelease(colorSpace);
    if (!context) fail(@"Could not create video bitmap context");
    CGContextSetRGBFillColor(context, 7.0 / 255.0, 18.0 / 255.0, 22.0 / 255.0, 1.0);
    CGContextFillRect(context, CGRectMake(0, 0, width, height));
    CGContextSetInterpolationQuality(context, kCGInterpolationHigh);
    CGContextDrawImage(context, CGRectMake(0, 0, width, height), image);
    CGContextRelease(context);
    CVPixelBufferUnlockBaseAddress(buffer, 0);
    return buffer;
}

static double encodeSilentVideo(
    NSDictionary *plan,
    NSArray<NSDictionary *> *scenes,
    NSURL *output
) {
    removeIfPresent(output);
    NSInteger width = [plan[@"width"] integerValue];
    NSInteger height = [plan[@"height"] integerValue];
    int32_t fps = [plan[@"fps"] intValue];
    NSError *error = nil;
    AVAssetWriter *writer = [AVAssetWriter assetWriterWithURL:output fileType:AVFileTypeMPEG4 error:&error];
    if (!writer) fail([NSString stringWithFormat:@"Could not create video writer: %@", error]);
    NSDictionary *compression = @{
        AVVideoAverageBitRateKey: @5500000,
        AVVideoProfileLevelKey: AVVideoProfileLevelH264HighAutoLevel,
        AVVideoMaxKeyFrameIntervalKey: @(fps * 4),
    };
    NSDictionary *settings = @{
        AVVideoCodecKey: AVVideoCodecTypeH264,
        AVVideoWidthKey: @(width),
        AVVideoHeightKey: @(height),
        AVVideoCompressionPropertiesKey: compression,
    };
    AVAssetWriterInput *input = [AVAssetWriterInput assetWriterInputWithMediaType:AVMediaTypeVideo outputSettings:settings];
    input.expectsMediaDataInRealTime = NO;
    NSDictionary *sourceAttributes = @{
        (NSString *)kCVPixelBufferPixelFormatTypeKey: @(kCVPixelFormatType_32BGRA),
        (NSString *)kCVPixelBufferWidthKey: @(width),
        (NSString *)kCVPixelBufferHeightKey: @(height),
    };
    AVAssetWriterInputPixelBufferAdaptor *adaptor = [
        AVAssetWriterInputPixelBufferAdaptor
        assetWriterInputPixelBufferAdaptorWithAssetWriterInput:input
        sourcePixelBufferAttributes:sourceAttributes
    ];
    if (![writer canAddInput:input]) fail(@"H.264 video input is unsupported");
    [writer addInput:input];
    if (![writer startWriting]) {
        fail([NSString stringWithFormat:@"Could not start video writer: %@", writer.error]);
    }
    [writer startSessionAtSourceTime:kCMTimeZero];

    int64_t frameIndex = 0;
    for (NSDictionary *scene in scenes) {
        CGImageRef image = loadImage(scene[@"image"]);
        CVPixelBufferRef buffer = makePixelBuffer(image, width, height);
        CGImageRelease(image);
        NSInteger frameCount = MAX(1, (NSInteger)ceil([scene[@"duration"] doubleValue] * fps));
        for (NSInteger frame = 0; frame < frameCount; frame++) {
            while (!input.readyForMoreMediaData) usleep(2000);
            CMTime time = CMTimeMake(frameIndex, fps);
            if (![adaptor appendPixelBuffer:buffer withPresentationTime:time]) {
                fail([NSString stringWithFormat:@"Could not append frame: %@", writer.error]);
            }
            frameIndex++;
        }
        CVPixelBufferRelease(buffer);
    }
    [input markAsFinished];
    dispatch_semaphore_t semaphore = dispatch_semaphore_create(0);
    [writer finishWritingWithCompletionHandler:^{ dispatch_semaphore_signal(semaphore); }];
    dispatch_semaphore_wait(semaphore, DISPATCH_TIME_FOREVER);
    if (writer.status != AVAssetWriterStatusCompleted) {
        fail([NSString stringWithFormat:@"Video writer did not finish: %@", writer.error]);
    }
    return (double)frameIndex / (double)fps;
}

static double composeVideoAndAudio(
    NSArray<NSDictionary *> *scenes,
    NSURL *silentVideo,
    NSURL *output
) {
    removeIfPresent(output);
    AVURLAsset *videoAsset = [AVURLAsset URLAssetWithURL:silentVideo options:nil];
    AVAssetTrack *sourceVideo = [videoAsset tracksWithMediaType:AVMediaTypeVideo].firstObject;
    if (!sourceVideo) fail(@"Silent video has no video track");
    AVMutableComposition *composition = [AVMutableComposition composition];
    AVMutableCompositionTrack *videoTrack = [
        composition
        addMutableTrackWithMediaType:AVMediaTypeVideo
        preferredTrackID:kCMPersistentTrackID_Invalid
    ];
    NSError *error = nil;
    if (![videoTrack insertTimeRange:CMTimeRangeMake(kCMTimeZero, videoAsset.duration)
                             ofTrack:sourceVideo
                              atTime:kCMTimeZero
                               error:&error]) {
        fail([NSString stringWithFormat:@"Could not insert video track: %@", error]);
    }
    videoTrack.preferredTransform = sourceVideo.preferredTransform;
    AVMutableCompositionTrack *audioTrack = [
        composition
        addMutableTrackWithMediaType:AVMediaTypeAudio
        preferredTrackID:kCMPersistentTrackID_Invalid
    ];
    CMTime cursor = kCMTimeZero;
    for (NSDictionary *scene in scenes) {
        NSURL *audioURL = [NSURL fileURLWithPath:scene[@"audio"]];
        AVURLAsset *audioAsset = [AVURLAsset URLAssetWithURL:audioURL options:nil];
        AVAssetTrack *sourceAudio = [audioAsset tracksWithMediaType:AVMediaTypeAudio].firstObject;
        if (!sourceAudio) fail([NSString stringWithFormat:@"Narration has no audio track: %@", audioURL.path]);
        CMTime offset = CMTimeMakeWithSeconds([scene[@"audioOffset"] doubleValue], 600);
        CMTime insertion = CMTimeAdd(cursor, offset);
        error = nil;
        if (![audioTrack insertTimeRange:CMTimeRangeMake(kCMTimeZero, audioAsset.duration)
                                 ofTrack:sourceAudio
                                  atTime:insertion
                                   error:&error]) {
            fail([NSString stringWithFormat:@"Could not insert narration: %@", error]);
        }
        cursor = CMTimeAdd(cursor, CMTimeMakeWithSeconds([scene[@"duration"] doubleValue], 600));
    }
    AVAssetExportSession *exporter = [
        [AVAssetExportSession alloc]
        initWithAsset:composition
        presetName:AVAssetExportPresetHighestQuality
    ];
    if (!exporter) fail(@"Could not create media exporter");
    exporter.outputURL = output;
    exporter.outputFileType = AVFileTypeMPEG4;
    exporter.shouldOptimizeForNetworkUse = YES;
    dispatch_semaphore_t semaphore = dispatch_semaphore_create(0);
    [exporter exportAsynchronouslyWithCompletionHandler:^{ dispatch_semaphore_signal(semaphore); }];
    dispatch_semaphore_wait(semaphore, DISPATCH_TIME_FOREVER);
    if (exporter.status != AVAssetExportSessionStatusCompleted) {
        fail([NSString stringWithFormat:@"Could not export final MP4: %@", exporter.error]);
    }
    AVURLAsset *result = [AVURLAsset URLAssetWithURL:output options:nil];
    return CMTimeGetSeconds(result.duration);
}

static void writePreview(NSURL *videoURL) {
    AVURLAsset *asset = [AVURLAsset URLAssetWithURL:videoURL options:nil];
    AVAssetImageGenerator *generator = [[AVAssetImageGenerator alloc] initWithAsset:asset];
    generator.appliesPreferredTrackTransform = YES;
    NSError *error = nil;
    CGImageRef frame = [
        generator
        copyCGImageAtTime:CMTimeMakeWithSeconds(1.0, 600)
        actualTime:NULL
        error:&error
    ];
    if (!frame) fail([NSString stringWithFormat:@"Could not extract preview: %@", error]);
    NSURL *previewURL = [
        [[videoURL URLByDeletingPathExtension] URLByAppendingPathExtension:@"preview"]
        URLByAppendingPathExtension:@"png"
    ];
    removeIfPresent(previewURL);
    CGImageDestinationRef destination = CGImageDestinationCreateWithURL(
        (__bridge CFURLRef)previewURL,
        CFSTR("public.png"),
        1,
        NULL
    );
    if (!destination) fail(@"Could not create preview PNG destination");
    CGImageDestinationAddImage(destination, frame, NULL);
    if (!CGImageDestinationFinalize(destination)) fail(@"Could not write preview PNG");
    CFRelease(destination);
    CGImageRelease(frame);
}

static void verifyOutput(NSURL *videoURL, NSInteger expectedWidth, NSInteger expectedHeight, float expectedFPS) {
    AVURLAsset *asset = [AVURLAsset URLAssetWithURL:videoURL options:nil];
    NSArray<AVAssetTrack *> *videoTracks = [asset tracksWithMediaType:AVMediaTypeVideo];
    NSArray<AVAssetTrack *> *audioTracks = [asset tracksWithMediaType:AVMediaTypeAudio];
    if (videoTracks.count != 1 || audioTracks.count < 1) {
        fail([NSString stringWithFormat:@"Expected one video and at least one audio track; found %lu and %lu",
             (unsigned long)videoTracks.count, (unsigned long)audioTracks.count]);
    }
    AVAssetTrack *track = videoTracks.firstObject;
    CGSize transformed = CGSizeApplyAffineTransform(track.naturalSize, track.preferredTransform);
    NSInteger width = (NSInteger)llround(fabs(transformed.width));
    NSInteger height = (NSInteger)llround(fabs(transformed.height));
    if (width != expectedWidth || height != expectedHeight) {
        fail([NSString stringWithFormat:@"Unexpected output dimensions: %ldx%ld", (long)width, (long)height]);
    }
    if (fabs(track.nominalFrameRate - expectedFPS) > 0.1) {
        fail([NSString stringWithFormat:@"Unexpected output frame rate: %.3f", track.nominalFrameRate]);
    }
    printf("Verified output: %ldx%ld at %.3f fps with %lu audio track(s)\n",
           (long)width, (long)height, track.nominalFrameRate, (unsigned long)audioTracks.count);
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc != 4) {
            fail(@"Usage: encode_demo_video PLAN_JSON SILENT_MP4 OUTPUT_MP4");
        }
        NSString *planPath = [NSString stringWithUTF8String:argv[1]];
        NSData *data = [NSData dataWithContentsOfFile:planPath];
        if (!data) fail([NSString stringWithFormat:@"Could not read plan: %@", planPath]);
        NSError *error = nil;
        NSDictionary *plan = [NSJSONSerialization JSONObjectWithData:data options:0 error:&error];
        if (!plan) fail([NSString stringWithFormat:@"Invalid plan JSON: %@", error]);
        NSInteger width = [plan[@"width"] integerValue];
        NSInteger height = [plan[@"height"] integerValue];
        int32_t fps = [plan[@"fps"] intValue];
        NSArray<NSDictionary *> *scenes = plan[@"scenes"];
        if (width != 1920 || height != 1080 || fps <= 0 || scenes.count == 0) {
            fail(@"Plan must contain 1920x1080 scenes at a positive frame rate");
        }
        NSURL *silentURL = [NSURL fileURLWithPath:[NSString stringWithUTF8String:argv[2]]];
        NSURL *outputURL = [NSURL fileURLWithPath:[NSString stringWithUTF8String:argv[3]]];
        double silentDuration = encodeSilentVideo(plan, scenes, silentURL);
        double finalDuration = composeVideoAndAudio(scenes, silentURL, outputURL);
        writePreview(outputURL);
        verifyOutput(outputURL, width, height, (float)fps);
        printf("Encoded %.3f s silent video and %.3f s final MP4\n", silentDuration, finalDuration);
    }
    return 0;
}
