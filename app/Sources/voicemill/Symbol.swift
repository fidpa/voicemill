// Symbol.swift - symbol of the menu bar: four organ pipes
//
// Four pipes stand for the voices. Drawn as a template image (black and transparency only),
// so that macOS tints it itself in light and dark mode. 18 × 18 points, coordinates from top to
// bottom. States without colour: outline (service off or error), filled (ready), dot at the top
// left (loading or speaking), slash (muted, or only with headphones and none are there: both mean
// nothing plays here), exclamation mark at the top right above the shortest pipe (audio output
// failing). While solo applies, only the tallest pipe stays strong, the others are pale: one voice
// speaks alone. Like the solo lamp on a mixing desk, a forgotten solo should not look like a defect.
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

    /// Pipe that stays strong during solo (the tallest), and opacity of the others
    private static let soloPipe = 1
    private static let soloPale: CGFloat = 0.3

    static func organPipes(_ phase: Phase = .ready, mute: Bool = false,
                           noHeadphones: Bool = false, failing: Bool = false,
                           solo: Bool = false) -> NSImage {
        let silent = mute || noHeadphones
        let filled = phase == .ready || phase == .speaking
        let dot = phase == .loading || phase == .speaking
        let image = NSImage(size: NSSize(width: 18, height: 18), flipped: true) { frame in
            NSColor.black.set()
            NSGraphicsContext.saveGraphicsState()
            if silent {
                // The pipes leave out a band around the stroke; so it stays visible on filled
                // pipes as well
                let mask = NSBezierPath(rect: frame)
                mask.move(to: NSPoint(x: 0.2, y: 20.2))
                mask.line(to: NSPoint(x: 20.2, y: 0.2))
                mask.line(to: NSPoint(x: 17.8, y: -2.2))
                mask.line(to: NSPoint(x: -2.2, y: 17.8))
                mask.close()
                mask.windingRule = .evenOdd
                mask.addClip()
            }
            for (number, pipe) in pipes.enumerated() {
                let color = solo && number != soloPipe
                    ? NSColor.black.withAlphaComponent(soloPale) : NSColor.black
                color.set()
                if filled {
                    outline(pipe.x, pipe.top, inset: 0).fill()
                    // The mouth is narrower than the pipe; across the full width it would read
                    // as a band, and the pipes would look like pencils
                    NSColor.clear.setFill()
                    NSRect(x: pipe.x + 0.6, y: mouth.top, width: width - 1.2,
                           height: mouth.height).fill(using: .copy)
                    color.set()
                } else {
                    // Inset by half the line width, otherwise the pipes touch each other; the
                    // mouth as a stroke, otherwise they would look like crayons
                    let shape = outline(pipe.x, pipe.top, inset: 0.45)
                    shape.lineWidth = 0.9
                    shape.stroke()
                    NSRect(x: pipe.x + 0.9, y: mouth.top, width: width - 1.8,
                           height: 0.9).fill()
                }
            }
            NSColor.black.set()
            if dot {
                NSBezierPath(ovalIn: NSRect(x: 1.2, y: 1.2, width: 3.2, height: 3.2)).fill()
            }
            NSGraphicsContext.restoreGraphicsState()
            if silent {
                let slash = NSBezierPath()
                slash.move(to: NSPoint(x: 1.5, y: 16.5))
                slash.line(to: NSPoint(x: 16.5, y: 1.5))
                slash.lineCapStyle = .round
                slash.lineWidth = 1.4
                slash.stroke()
            }
            if failing {
                // Above the right pipe (top edge 7.5) there is room; bar and dot like an
                // exclamation mark
                NSBezierPath(roundedRect: NSRect(x: 14.6, y: 0.3, width: 1.8, height: 3.7),
                             xRadius: 0.9, yRadius: 0.9).fill()
                NSBezierPath(ovalIn: NSRect(x: 14.7, y: 4.6, width: 1.6, height: 1.6)).fill()
            }
            return true
        }
        image.isTemplate = true
        image.accessibilityDescription = failing ? Texts.symbolFailing
            : noHeadphones && !mute ? Texts.symbolNoHeadphones
            : solo ? Texts.symbolSolo : Texts.symbolDescription
        return image
    }

    /// Body and foot of a pipe as one path, moved inwards by inset
    private static func outline(_ x0: CGFloat, _ top0: CGFloat, inset: CGFloat) -> NSBezierPath {
        let x = x0 + inset, top = top0 + inset, width = width - 2 * inset
        let footBottom = footBottom - inset
        let r: CGFloat = 0.4
        let shape = NSBezierPath()
        shape.move(to: NSPoint(x: x, y: footTop))
        shape.line(to: NSPoint(x: x, y: top + r))
        shape.appendArc(withCenter: NSPoint(x: x + r, y: top + r), radius: r,
                        startAngle: 180, endAngle: 270)
        shape.line(to: NSPoint(x: x + width - r, y: top))
        shape.appendArc(withCenter: NSPoint(x: x + width - r, y: top + r), radius: r,
                        startAngle: 270, endAngle: 360)
        shape.line(to: NSPoint(x: x + width, y: footTop))
        shape.line(to: NSPoint(x: x + width / 2 + 0.5, y: footBottom))
        shape.line(to: NSPoint(x: x + width / 2 - 0.5, y: footBottom))
        shape.close()
        return shape
    }
}
