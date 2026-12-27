// Local, offline numeric OCR for result-screen crops. No game/device access.
import Foundation
import AppKit
import Vision
for path in CommandLine.arguments.dropFirst() {
    do {
        guard let image = NSImage(contentsOfFile: path),
              let cg = image.cgImage(forProposedRect: nil, context: nil, hints: nil)
        else { throw NSError(domain: "reward-ocr", code: 1) }
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.recognitionLanguages = ["ko-KR", "en-US"]
        request.minimumTextHeight = 0.01
        try VNImageRequestHandler(cgImage: cg).perform([request])
        let rows = (request.results ?? []).compactMap { observation -> [String: Any]? in
            guard let candidate = observation.topCandidates(1).first else { return nil }
            return ["text": candidate.string, "confidence": candidate.confidence]
        }
        let data = try JSONSerialization.data(withJSONObject: ["path": path, "rows": rows])
        print(String(data: data, encoding: .utf8)!)
    } catch {
        fputs("reward OCR: \(error)\n", stderr)
        exit(1)
    }
}
