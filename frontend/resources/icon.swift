// Draws the DevPulse app icon and launch screen (no alpha):
//   swift icon.swift icon.png            -> 1024x1024 icon
//   swift icon.swift splash.png splash   -> 2732x2732 launch image (flat background, small mark)
import AppKit

let splash = CommandLine.arguments.count > 2 && CommandLine.arguments[2] == "splash"
let S: CGFloat = splash ? 2732 : 1024
let K: CGFloat = splash ? 0.6 : 1  // the mark is drawn in a 1024 box scaled by K, centred
let cs = CGColorSpaceCreateDeviceRGB()
let ctx = CGContext(data: nil, width: Int(S), height: Int(S), bitsPerComponent: 8, bytesPerRow: 0,
                    space: cs, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
func c(_ hex: UInt32, _ a: CGFloat = 1) -> CGColor {
    CGColor(red: CGFloat((hex >> 16) & 255) / 255, green: CGFloat((hex >> 8) & 255) / 255,
            blue: CGFloat(hex & 255) / 255, alpha: a)
}
// Background: diagonal dark gradient (CG origin is bottom-left).
if splash {
    ctx.setFillColor(c(0x0b0c0e))
    ctx.fill(CGRect(x: 0, y: 0, width: S, height: S))
} else {
    let bg = CGGradient(colorsSpace: cs, colors: [c(0x1a1e23), c(0x07080a)] as CFArray, locations: [0, 1])!
    ctx.drawLinearGradient(bg, start: CGPoint(x: 0, y: S), end: CGPoint(x: S, y: 0), options: [])
}
let O = (S - 1024 * K) / 2  // offset of the 1024 box
ctx.translateBy(x: O, y: O)
ctx.scaleBy(x: K, y: K)
// Soft green glow in the middle.
let glow = CGGradient(colorsSpace: cs, colors: [c(0x10b981, 0.30), c(0x10b981, 0)] as CFArray, locations: [0, 1])!
ctx.drawRadialGradient(glow, startCenter: CGPoint(x: 512, y: 512), startRadius: 0,
                       endCenter: CGPoint(x: 512, y: 512), endRadius: 1024 * 0.55, options: [])
// The pulse line (same shape as the favicon), y flipped for CG.
let pts: [(CGFloat, CGFloat)] = [(160, 544), (320, 544), (416, 288), (576, 768), (672, 544), (864, 544)]
let path = CGMutablePath()
path.move(to: CGPoint(x: pts[0].0, y: 1024 - pts[0].1))
for p in pts.dropFirst() { path.addLine(to: CGPoint(x: p.0, y: 1024 - p.1)) }
ctx.setLineCap(.round)
ctx.setLineJoin(.round)
// Halo
ctx.saveGState()
ctx.setShadow(offset: .zero, blur: 60, color: c(0x10b981, 0.9))
ctx.addPath(path)
ctx.setLineWidth(68)
ctx.setStrokeColor(c(0x10b981))
ctx.strokePath()
ctx.restoreGState()
// Gradient stroke on top
ctx.saveGState()
ctx.addPath(path)
ctx.setLineWidth(68)
ctx.replacePathWithStrokedPath()
ctx.clip()
let line = CGGradient(colorsSpace: cs, colors: [c(0x6ee7b7), c(0x10b981), c(0x059669)] as CFArray,
                      locations: [0, 0.5, 1])!
ctx.drawLinearGradient(line, start: CGPoint(x: 160, y: 0), end: CGPoint(x: 864, y: 0), options: [.drawsBeforeStartLocation, .drawsAfterEndLocation])
ctx.restoreGState()

let rep = NSBitmapImageRep(cgImage: ctx.makeImage()!)
try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
