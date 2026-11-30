// usage: facebox <image.jpg>  -> prints "top bottom" of the largest face (0=top of image, 1=bottom), or "none"
import Vision
import AppKit
let url = URL(fileURLWithPath: CommandLine.arguments[1])
guard let img = NSImage(contentsOf: url), let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else { print("none"); exit(0) }
let req = VNDetectFaceRectanglesRequest()
try? VNImageRequestHandler(cgImage: cg, options: [:]).perform([req])
let faces = (req.results ?? []).sorted { $0.boundingBox.width * $0.boundingBox.height > $1.boundingBox.width * $1.boundingBox.height }
if let f = faces.first { let b = f.boundingBox; print(String(format: "%.3f %.3f", 1 - b.maxY, 1 - b.minY)) } else { print("none") }
