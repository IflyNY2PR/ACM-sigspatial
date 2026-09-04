// Parse JavaScript without executing it, using the macOS JavaScriptCore API.

#import <Foundation/Foundation.h>
#import <JavaScriptCore/JavaScriptCore.h>

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        if (argc < 2) {
            fprintf(stderr, "Usage: check_javascript_syntax FILE [FILE ...]\n");
            return 2;
        }
        JSGlobalContextRef context = JSGlobalContextCreate(NULL);
        int status = 0;
        for (int index = 1; index < argc; index++) {
            NSString *path = [NSString stringWithUTF8String:argv[index]];
            NSError *error = nil;
            NSString *source = [NSString stringWithContentsOfFile:path
                                                         encoding:NSUTF8StringEncoding
                                                            error:&error];
            if (!source) {
                fprintf(stderr, "%s: could not read: %s\n", argv[index], error.description.UTF8String);
                status = 1;
                continue;
            }
            JSStringRef script = JSStringCreateWithCFString((__bridge CFStringRef)source);
            JSStringRef sourceURL = JSStringCreateWithUTF8CString(argv[index]);
            JSValueRef exception = NULL;
            bool valid = JSCheckScriptSyntax(context, script, sourceURL, 1, &exception);
            if (!valid) {
                JSStringRef description = JSValueToStringCopy(context, exception, NULL);
                size_t maximum = JSStringGetMaximumUTF8CStringSize(description);
                char *buffer = calloc(maximum, 1);
                JSStringGetUTF8CString(description, buffer, maximum);
                fprintf(stderr, "%s: %s\n", argv[index], buffer);
                free(buffer);
                JSStringRelease(description);
                status = 1;
            } else {
                printf("%s: syntax OK\n", argv[index]);
            }
            JSStringRelease(sourceURL);
            JSStringRelease(script);
        }
        JSGlobalContextRelease(context);
        return status;
    }
}
