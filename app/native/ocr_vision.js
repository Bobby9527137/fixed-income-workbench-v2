// Apple Vision OCR helper for 固收工作台 V2 (JXA, built into macOS; no extra install).
// Usage: osascript -l JavaScript ocr_vision.js <image-path> '<ops-json>'
// ops: {crop_top_ratio, invert, autocontrast, scale}
// Output: {"ok":true,"engine":"vision","width":W,"height":H,"boxes":[{text,x0,y0,x1,y1,score}]}
ObjC.import('Foundation');
ObjC.import('AppKit');
ObjC.import('CoreGraphics');
ObjC.import('CoreImage');
ObjC.import('Vision');

function run(argv) {
  try {
    var path = argv[0];
    if (!path) return JSON.stringify({ok: false, error: 'missing image path'});
    var ops = {};
    try { ops = JSON.parse(argv[1] || '{}'); } catch (e) {}
    var url = $.NSURL.fileURLWithPath(path);
    var ci = $.CIImage.imageWithContentsOfURL(url);
    if (!ci) return JSON.stringify({ok: false, error: 'cannot load image with CoreImage'});

    var ext = ci.extent;
    var W0 = Number(ext.size.width), H0 = Number(ext.size.height);
    if (!W0 || !H0) return JSON.stringify({ok: false, error: 'invalid image size'});

    // Keep the same operation order as the RapidOCR helper: crop -> invert/contrast -> scale.
    var cropRatio = Number(ops.crop_top_ratio || 0);
    if (cropRatio > 0 && cropRatio < 1) {
      var cropH = Math.max(1, Math.floor(H0 * cropRatio));
      ci = ci.imageByCroppingToRect($.CGRectMake(
        Number(ext.origin.x), Number(ext.origin.y) + H0 - cropH, W0, cropH
      ));
    }
    if (ops.invert) {
      var inv = $.CIFilter.filterWithName('CIColorInvert');
      inv.setValueForKey(ci, 'inputImage');
      if (inv.outputImage) ci = inv.outputImage;
    }
    if (ops.autocontrast) {
      var ctl = $.CIFilter.filterWithName('CIColorControls');
      ctl.setValueForKey(ci, 'inputImage');
      ctl.setValueForKey(1.25, 'inputContrast');
      if (ctl.outputImage) ci = ctl.outputImage;
    }
    var scale = Number(ops.scale || 1.0);
    if (scale > 0 && scale !== 1.0) {
      ci = ci.imageByApplyingTransform($.CGAffineTransformMakeScale(scale, scale));
    }

    var ext2 = ci.extent;
    var W = Math.round(Number(ext2.size.width));
    var H = Math.round(Number(ext2.size.height));
    if (!W || !H) return JSON.stringify({ok: false, error: 'invalid processed image size'});

    var handler = $.VNImageRequestHandler.alloc.initWithCIImageOptions(ci, $({}));
    var request = $.VNRecognizeTextRequest.alloc.init;
    request.recognitionLevel = 0; // VNRequestTextRecognitionLevelAccurate
    request.usesLanguageCorrection = true;
    request.recognitionLanguages = ['zh-Hans', 'en-US'];
    var err = Ref();
    var performed = handler.performRequestsError($([request]), err);
    var results = request.results;
    var boxes = [];
    if (results) {
      var n = results.count;
      for (var i = 0; i < n; i++) {
        var obs = results.objectAtIndex(i);
        var cands = obs.topCandidates(1);
        if (!cands || cands.count < 1) continue;
        var best = cands.objectAtIndex(0);
        var text = ObjC.unwrap(best.string).replace(/\s+/g, '');
        if (!text) continue;
        var conf = Number(best.confidence);
        var r = obs.boundingBox;
        var x = Number(r.origin.x), y = Number(r.origin.y);
        var w = Number(r.size.width), h = Number(r.size.height);
        boxes.push({
          text: text,
          x0: x * W,
          y0: (1 - y - h) * H,
          x1: (x + w) * W,
          y1: (1 - y) * H,
          score: conf
        });
      }
    }
    return JSON.stringify({
      ok: true,
      engine: 'vision',
      width: W,
      height: H,
      boxes: boxes,
      performed: !!performed,
      error: (err[0] ? ObjC.unwrap(err[0].localizedDescription) : '')
    });
  } catch (e) {
    return JSON.stringify({ok: false, error: String(e)});
  }
}
