// Offline OCR with pixel boxes for verified navigation. No game/device access.
import Foundation
import AppKit
import Vision
for path in CommandLine.arguments.dropFirst() {
 do {
  guard let im=NSImage(contentsOfFile:path),let cg=im.cgImage(forProposedRect:nil,context:nil,hints:nil) else {throw NSError(domain:"scene-ocr",code:1)}
  let req=VNRecognizeTextRequest();req.recognitionLevel = .accurate;req.recognitionLanguages=["ko-KR","en-US"];req.minimumTextHeight=0.009
  try VNImageRequestHandler(cgImage:cg).perform([req])
  let rows=(req.results ?? []).compactMap{ob->[String:Any]? in
   guard let c=ob.topCandidates(1).first else{return nil}
   let b=ob.boundingBox
   return ["text":c.string,"confidence":c.confidence,"box":[b.origin.x*Double(cg.width),(1-b.origin.y-b.height)*Double(cg.height),b.width*Double(cg.width),b.height*Double(cg.height)]]
  }
  let data=try JSONSerialization.data(withJSONObject:["path":path,"rows":rows]);print(String(data:data,encoding:.utf8)!)
 }catch{fputs("scene OCR: \(error)\n",stderr);exit(1)}
}
