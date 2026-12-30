// Reads raw BGRA frames on stdin, writes for each one a mask of the people in it: width and height as UInt32, then one byte per pixel.
// Usage: person WIDTH HEIGHT. Built with: swiftc -O tools/person.swift -o tools/person
import CoreVideo
import Foundation
import Vision

let w = Int(CommandLine.arguments[1])!, h = Int(CommandLine.arguments[2])!
let size = w * h * 4
let request = VNGeneratePersonSegmentationRequest()  // one request for all frames: it steadies the edge from frame to frame
request.qualityLevel = .balanced
request.outputPixelFormat = kCVPixelFormatType_OneComponent8
let handler = VNSequenceRequestHandler()

func readFrame() -> Data? {
    var data = Data(capacity: size)
    while data.count < size {
        guard let part = try? FileHandle.standardInput.read(upToCount: size - data.count), !part.isEmpty else { return nil }
        data.append(part)
    }
    return data
}

while let data = readFrame() {
    autoreleasepool {
        var out = Data()
        var buffer: CVPixelBuffer?
        CVPixelBufferCreate(nil, w, h, kCVPixelFormatType_32BGRA, [kCVPixelBufferIOSurfacePropertiesKey: [:]] as CFDictionary, &buffer)
        if let buffer {
            CVPixelBufferLockBaseAddress(buffer, [])
            let row = CVPixelBufferGetBytesPerRow(buffer), base = CVPixelBufferGetBaseAddress(buffer)!
            data.withUnsafeBytes { from in for y in 0..<h { memcpy(base + y * row, from.baseAddress! + y * w * 4, w * 4) } }
            CVPixelBufferUnlockBaseAddress(buffer, [])
            try? handler.perform([request], on: buffer)
            if let mask = request.results?.first?.pixelBuffer {
                CVPixelBufferLockBaseAddress(mask, .readOnly)
                let mw = CVPixelBufferGetWidth(mask), mh = CVPixelBufferGetHeight(mask), step = CVPixelBufferGetBytesPerRow(mask), from = CVPixelBufferGetBaseAddress(mask)!
                for n in [UInt32(mw), UInt32(mh)] { withUnsafeBytes(of: n.littleEndian) { out.append(contentsOf: $0) } }
                for y in 0..<mh { out.append(Data(bytes: from + y * step, count: mw)) }
                CVPixelBufferUnlockBaseAddress(mask, .readOnly)
            }
        }
        if out.isEmpty { out = Data(count: 8) }
        FileHandle.standardOutput.write(out)
    }
}
