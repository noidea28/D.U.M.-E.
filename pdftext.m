// Gets the words out of a PDF with Apple's own tools. Use: pdftext file.pdf
#import <PDFKit/PDFKit.h>

int main(int count, char **words) {
    @autoreleasepool {
        if (count < 2) return 1;
        PDFDocument *file = [[PDFDocument alloc] initWithURL:[NSURL fileURLWithPath:@(words[1])]];
        if (!file || file.isLocked) return 2;  // broken, or needs a password
        NSData *text = [(file.string ?: @"") dataUsingEncoding:NSUTF8StringEncoding];
        fwrite(text.bytes, 1, text.length, stdout);
        return 0;
    }
}
