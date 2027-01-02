// Dialog.swift - open modal windows without stopping the main queue
import Foundation

enum Dialog {
    /// A runModal in a block of the main queue would hold back all further blocks until the user
    /// closes it: results of the core, status and service would not arrive that long. Through the
    /// RunLoop they keep running
    static func open(_ block: @escaping () -> Void) {
        RunLoop.main.perform(inModes: [.default], block: block)
    }
}
