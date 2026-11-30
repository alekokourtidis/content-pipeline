import Foundation
import Vision
import AppKit
// usage: ocr img1 img2 ... ; prints JSON {path: [lines]}
var out: [String:[String]] = [:]
for p in CommandLine.arguments.dropFirst() {
    guard let img = NSImage(contentsOfFile: p), let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else { continue }
    let req = VNRecognizeTextRequest()
    req.recognitionLevel = .accurate
    req.usesLanguageCorrection = true
    let h = VNImageRequestHandler(cgImage: cg, options: [:])
    try? h.perform([req])
    let lines = (req.results ?? []).compactMap { $0.topCandidates(1).first }.filter { $0.confidence > 0.4 }.map { $0.string }
    out[p] = lines
}
let d = try! JSONSerialization.data(withJSONObject: out, options: [.sortedKeys])
print(String(data: d, encoding: .utf8)!)
