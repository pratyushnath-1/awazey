// Reads raw BGRA frames on stdin, writes the main face of each frame as one JSON line.
// Usage: faces WIDTH HEIGHT. Built with: swiftc -O tools/faces.swift -o tools/faces
import CoreGraphics
import Foundation
import Vision

let w = Int(CommandLine.arguments[1])!, h = Int(CommandLine.arguments[2])!
let size = w * h * 4
var last: CGRect? = nil
var lost = 0

func readFrame() -> Data? {
    var data = Data(capacity: size)
    while data.count < size {
        guard let part = try? FileHandle.standardInput.read(upToCount: size - data.count), !part.isEmpty else { return nil }
        data.append(part)
    }
    return data
}

func overlap(_ a: CGRect, _ b: CGRect) -> CGFloat {
    let i = a.intersection(b)
    if i.isNull { return 0 }
    let area = i.width * i.height
    return area / (a.width * a.height + b.width * b.height - area)
}

while let data = readFrame() {
    autoreleasepool {
        var line = "null"
        let info = CGImageAlphaInfo.noneSkipFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue
        if let provider = CGDataProvider(data: data as CFData),
           let image = CGImage(width: w, height: h, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: w * 4,
                               space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGBitmapInfo(rawValue: info),
                               provider: provider, decode: nil, shouldInterpolate: false, intent: .defaultIntent) {
            let request = VNDetectFaceLandmarksRequest()
            try? VNImageRequestHandler(cgImage: image, options: [:]).perform([request])
            let faces = request.results ?? []
            // Stay with the same person; otherwise take the largest face.
            var face = faces.max { $0.boundingBox.width * $0.boundingBox.height < $1.boundingBox.width * $1.boundingBox.height }
            if let l = last, let same = faces.max(by: { overlap($0.boundingBox, l) < overlap($1.boundingBox, l) }),
               overlap(same.boundingBox, l) > 0.2 { face = same }
            if let f = face, let marks = f.landmarks, let contour = marks.faceContour, let nose = marks.noseCrest {
                last = f.boundingBox
                lost = 0
                let box = CGSize(width: w, height: h)
                func points(_ r: VNFaceLandmarkRegion2D) -> [[Double]] {
                    r.pointsInImage(imageSize: box).map { [Double($0.x), Double(CGFloat(h) - $0.y)] }
                }
                let out: [String: Any] = ["contour": points(contour), "nose": points(nose),
                                          "yaw": f.yaw?.doubleValue ?? 0, "confidence": Double(f.confidence)]
                if let json = try? JSONSerialization.data(withJSONObject: out) { line = String(data: json, encoding: .utf8)! }
            } else {
                lost += 1
                if lost > 12 { last = nil }
            }
        }
        FileHandle.standardOutput.write((line + "\n").data(using: .utf8)!)
    }
}
