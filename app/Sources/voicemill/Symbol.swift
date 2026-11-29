// Symbol.swift - symbol of the menu bar: four organ pipes
//
// Four pipes stand for the four voices. Drawn as a template image (black and transparency only),
// so that macOS tints it itself in light and dark mode. 18 × 18 points, coordinates from top to
// bottom.
import AppKit

enum Symbol {
    /// Pipes from left to right: left edge and top edge
    private static let pipes: [(x: CGFloat, top: CGFloat)] = [
        (1.5, 6), (5.5, 1.5), (9.5, 3.5), (13.5, 7.5),
    ]
    private static let width: CGFloat = 3
    private static let footTop: CGFloat = 12.4     // transition from the body to the foot
    private static let footBottom: CGFloat = 16.5  // tip of the foot
    private static let mouth = (top: CGFloat(10.3), height: CGFloat(1.1))  // cut-out mouth

    static func organPipes() -> NSImage {
        let image = NSImage(size: NSSize(width: 18, height: 18), flipped: true) { _ in
            NSColor.black.setFill()
            for pipe in pipes {
                let body = NSRect(x: pipe.x, y: pipe.top, width: width,
                                  height: footTop - pipe.top)
                NSBezierPath(roundedRect: body, xRadius: 0.4, yRadius: 0.4).fill()
                let foot = NSBezierPath()
                foot.move(to: NSPoint(x: pipe.x, y: footTop))
                foot.line(to: NSPoint(x: pipe.x + width, y: footTop))
                foot.line(to: NSPoint(x: pipe.x + width / 2 + 0.5, y: footBottom))
                foot.line(to: NSPoint(x: pipe.x + width / 2 - 0.5, y: footBottom))
                foot.close()
                foot.fill()
                // The mouth is narrower than the pipe; across the full width it would read as a
                // band, and the pipes would look like pencils
                NSColor.clear.setFill()
                NSRect(x: pipe.x + 0.6, y: mouth.top, width: width - 1.2, height: mouth.height)
                    .fill(using: .copy)
                NSColor.black.setFill()
            }
            return true
        }
        image.isTemplate = true
        image.accessibilityDescription = Texts.symbolDescription
        return image
    }
}
