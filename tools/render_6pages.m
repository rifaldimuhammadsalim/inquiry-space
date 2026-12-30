#import <Foundation/Foundation.h>
#import <PDFKit/PDFKit.h>
#import <AppKit/AppKit.h>

static NSBitmapImageRep* renderPage(PDFPage *page, double scale) {
    CGRect box = [page boundsForBox:kPDFDisplayBoxMediaBox];
    int imgW = (int)llround(box.size.width * scale);
    int imgH = (int)llround(box.size.height * scale);
    NSBitmapImageRep *rep = [[NSBitmapImageRep alloc]
        initWithBitmapDataPlanes:NULL
                      pixelsWide:imgW
                      pixelsHigh:imgH
                   bitsPerSample:8
                 samplesPerPixel:4
                        hasAlpha:YES
                        isPlanar:NO
                  colorSpaceName:NSCalibratedRGBColorSpace
                     bytesPerRow:0
                    bitsPerPixel:0];
    NSGraphicsContext *gctx = [NSGraphicsContext graphicsContextWithBitmapImageRep:rep];
    [NSGraphicsContext saveGraphicsState];
    [NSGraphicsContext setCurrentContext:gctx];
    CGContextRef cg = [gctx CGContext];
    CGContextSetRGBFillColor(cg, 1, 1, 1, 1);
    CGContextFillRect(cg, CGRectMake(0, 0, imgW, imgH));
    CGContextScaleCTM(cg, scale, scale);
    [page drawWithBox:kPDFDisplayBoxMediaBox toContext:cg];
    [NSGraphicsContext restoreGraphicsState];
    return rep;
}

static double inkRatio(PDFPage *page) {
    CGRect box = [page boundsForBox:kPDFDisplayBoxMediaBox];
    double scale = 100.0 / MAX(box.size.width, 1.0);
    NSBitmapImageRep *rep = renderPage(page, scale);
    NSInteger w = rep.pixelsWide, h = rep.pixelsHigh;
    unsigned char *data = rep.bitmapData;
    NSInteger bpr = rep.bytesPerRow;
    NSInteger nonWhite = 0, total = w * h;
    for (NSInteger y = 0; y < h; y++) {
        unsigned char *row = data + y * bpr;
        for (NSInteger x = 0; x < w; x++) {
            if (row[x*4] < 242 || row[x*4+1] < 242 || row[x*4+2] < 242) nonWhite++;
        }
    }
    return total > 0 ? (double)nonWhite / (double)total : 0.0;
}

static BOOL savePng(NSBitmapImageRep *rep, NSString *outPath) {
    NSData *png = [rep representationUsingType:NSBitmapImageFileTypePNG properties:@{}];
    return [png writeToFile:outPath atomically:YES];
}

// Batch TSV lines:
//   exact  <pdfPath>  <outDir>  6  <scale>   -> pages 1..6 verbatim (for preview-*-6p.pdf)
//   smart  <pdfPath>  <outDir>  6  <scale>   -> 6 richly illustrated non-blank pages
int main(int argc, const char * argv[]) {
    @autoreleasepool {
        if (argc < 3 || strcmp(argv[1], "--batch") != 0) {
            fprintf(stderr, "Usage: render_6pages --batch <jobs.tsv>\n");
            return 1;
        }
        NSString *tsv = [NSString stringWithContentsOfFile:[NSString stringWithUTF8String:argv[2]] encoding:NSUTF8StringEncoding error:nil];
        NSArray<NSString *> *lines = [tsv componentsSeparatedByCharactersInSet:[NSCharacterSet newlineCharacterSet]];
        int ok = 0, fail = 0;
        for (NSString *line in lines) {
            if (line.length == 0) continue;
            NSArray<NSString *> *cols = [line componentsSeparatedByString:@"\t"];
            if (cols.count < 3) continue;
            NSString *mode = cols[0];
            NSString *pdfPath = cols[1];
            NSString *outDir = cols[2];
            int count = cols.count >= 4 ? [cols[3] intValue] : 6;
            double scale = cols.count >= 5 ? [cols[4] doubleValue] : 1.35;

            PDFDocument *doc = [[PDFDocument alloc] initWithURL:[NSURL fileURLWithPath:pdfPath]];
            if (!doc || doc.pageCount == 0) {
                fprintf(stderr, "ERR open: %s\n", pdfPath.UTF8String);
                fail++;
                continue;
            }
            NSInteger n = (NSInteger)doc.pageCount;
            NSMutableArray<NSNumber *> *picked = [NSMutableArray array];

            if ([mode isEqualToString:@"exact"]) {
                for (NSInteger i = 0; i < count && i < n; i++) [picked addObject:@(i)];
            } else {
                // Pick 6 distinct visually rich pages across the book
                double fracs[6] = {0.04, 0.14, 0.28, 0.46, 0.66, 0.84};
                for (int k = 0; k < count && k < 6; k++) {
                    NSInteger target = (NSInteger)llround(fracs[k] * (double)n);
                    if (k == 0 && n <= 40) target = 0; // include title/opening spread for short picture books
                    if (target < 0) target = 0;
                    if (target >= n) target = n - 1;
                    NSInteger bestIdx = target;
                    double bestInk = -1.0;
                    for (NSInteger off = 0; off <= 12; off++) {
                        NSInteger cand = target + off;
                        if (cand >= n) break;
                        if ([picked containsObject:@(cand)]) continue;
                        double ink = inkRatio([doc pageAtIndex:cand]);
                        if (ink > 0.03) { bestIdx = cand; bestInk = ink; break; }
                        if (ink > bestInk) { bestInk = ink; bestIdx = cand; }
                    }
                    if (![picked containsObject:@(bestIdx)]) [picked addObject:@(bestIdx)];
                }
            }

            BOOL allOk = YES;
            for (NSUInteger i = 0; i < picked.count; i++) {
                NSInteger pIdx = [picked[i] integerValue];
                PDFPage *pg = [doc pageAtIndex:pIdx];
                NSBitmapImageRep *rep = renderPage(pg, scale);
                NSString *outPath = [outDir stringByAppendingPathComponent:[NSString stringWithFormat:@"page-%lu.png", (unsigned long)(i + 1)]];
                if (!savePng(rep, outPath)) { allOk = NO; break; }
            }
            if (allOk) ok++; else fail++;
        }
        printf("RENDER_6PAGES DONE: ok=%d fail=%d\n", ok, fail);
        return fail > 0 ? 1 : 0;
    }
}
