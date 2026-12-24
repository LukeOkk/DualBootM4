import AppKit
import Foundation

struct IconPanel {
    let rect: CGRect
    let start: NSColor
    let end: NSColor
}

func roundedPath(_ rect: CGRect, radius: CGFloat) -> NSBezierPath {
    NSBezierPath(roundedRect: rect, xRadius: radius, yRadius: radius)
}

func drawIcon(size: Int, destination: URL) throws {
    let side = CGFloat(size)
    let bitmap = NSBitmapImageRep(
        bitmapDataPlanes: nil,
        pixelsWide: size,
        pixelsHigh: size,
        bitsPerSample: 8,
        samplesPerPixel: 4,
        hasAlpha: true,
        isPlanar: false,
        colorSpaceName: .deviceRGB,
        bytesPerRow: 0,
        bitsPerPixel: 0
    )!
    guard let context = NSGraphicsContext(bitmapImageRep: bitmap) else {
        throw CocoaError(.fileWriteUnknown)
    }
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = context
    defer { NSGraphicsContext.restoreGraphicsState() }

    NSColor.clear.setFill()
    NSBezierPath(rect: CGRect(x: 0, y: 0, width: side, height: side)).fill()

    let inset = side * 0.055
    let tile = CGRect(x: inset, y: inset, width: side - inset * 2, height: side - inset * 2)
    let tilePath = roundedPath(tile, radius: side * 0.23)
    NSColor(calibratedWhite: 0.045, alpha: 1).setFill()
    tilePath.fill()

    let glow = NSGradient(colors: [
        NSColor(calibratedRed: 0.15, green: 0.37, blue: 0.71, alpha: 1),
        NSColor(calibratedRed: 0.21, green: 0.63, blue: 0.77, alpha: 1),
        NSColor(calibratedRed: 0.56, green: 0.48, blue: 0.83, alpha: 1)
    ])!
    glow.draw(in: tilePath, angle: 28)

    let gap = side * 0.075
    let region = CGRect(x: side * 0.225, y: side * 0.21, width: side * 0.55, height: side * 0.58)
    let panelW = (region.width - gap) / 2
    let panelH = (region.height - gap * 1.25) / 2
    let panels = [
        IconPanel(rect: CGRect(x: region.minX, y: region.midY + gap * 0.13, width: panelW * 0.94, height: panelH * 0.92), start: .white, end: NSColor(calibratedWhite: 0.84, alpha: 1)),
        IconPanel(rect: CGRect(x: region.minX + panelW + gap, y: region.midY + gap * 0.13, width: panelW, height: panelH), start: NSColor(calibratedRed: 0.86, green: 0.95, blue: 1, alpha: 1), end: NSColor(calibratedRed: 0.64, green: 0.83, blue: 0.97, alpha: 1)),
        IconPanel(rect: CGRect(x: region.minX + side * 0.025, y: region.minY, width: panelW * 0.9, height: panelH * 0.91), start: NSColor(calibratedRed: 0.87, green: 0.92, blue: 1, alpha: 1), end: NSColor(calibratedRed: 0.65, green: 0.73, blue: 0.96, alpha: 1)),
        IconPanel(rect: CGRect(x: region.minX + panelW + gap, y: region.minY - side * 0.015, width: panelW * 0.94, height: panelH * 0.96), start: NSColor(calibratedRed: 0.9, green: 0.82, blue: 1, alpha: 1), end: NSColor(calibratedRed: 0.67, green: 0.58, blue: 0.91, alpha: 1))
    ]

    for panel in panels {
        let path = roundedPath(panel.rect, radius: max(1, side * 0.045))
        NSGradient(colors: [panel.start, panel.end])?.draw(in: path, angle: 90)
    }

    guard let png = bitmap.representation(using: .png, properties: [:]) else {
        throw CocoaError(.fileWriteUnknown)
    }
    try png.write(to: destination)
}

func appendUInt32(_ value: UInt32, to data: inout Data) {
    data.append(UInt8((value >> 24) & 0xFF))
    data.append(UInt8((value >> 16) & 0xFF))
    data.append(UInt8((value >> 8) & 0xFF))
    data.append(UInt8(value & 0xFF))
}

let outputPath = CommandLine.arguments.dropFirst().first ?? "DualBootM4.icns"
let outputURL = URL(fileURLWithPath: outputPath)
let parent = outputURL.deletingLastPathComponent()
let iconset = parent.appendingPathComponent("DualBootM4-\(UUID().uuidString).iconset", isDirectory: true)
try FileManager.default.createDirectory(at: iconset, withIntermediateDirectories: true)
defer { try? FileManager.default.removeItem(at: iconset) }

let images: [(Int, String)] = [
    (16, "icp4"),
    (32, "icp5"),
    (64, "icp6"),
    (128, "ic07"),
    (256, "ic08"),
    (512, "ic09"),
    (1024, "ic10")
]
for (size, type) in images {
    try drawIcon(size: size, destination: iconset.appendingPathComponent("\(type).png"))
}

var icon = Data([0x69, 0x63, 0x6E, 0x73, 0, 0, 0, 0])
for (_, type) in images {
    let png = try Data(contentsOf: iconset.appendingPathComponent("\(type).png"))
    icon.append(contentsOf: type.utf8)
    appendUInt32(UInt32(png.count + 8), to: &icon)
    icon.append(png)
}
let length = UInt32(icon.count)
icon[4] = UInt8((length >> 24) & 0xFF)
icon[5] = UInt8((length >> 16) & 0xFF)
icon[6] = UInt8((length >> 8) & 0xFF)
icon[7] = UInt8(length & 0xFF)
try icon.write(to: outputURL, options: .atomic)
