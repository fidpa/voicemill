// Quitting.swift - whether macOS may close the app after an action from the Shortcuts app
//
// If an action starts the app, linkd asks it by AppleEvent 30 s after the last action to quit
// (measured on Stimmwerk on 2026-12-31 under macOS 27.3; it is not documented). That is right as
// long as only an automation needed it. If the user has used it themselves since then, the symbol
// would vanish under their hand. Every other request counts: menu, logout, update, osascript.
import AppKit
import os

enum Quitting {
    /// Used since the start: menu, click on the symbol, keyboard shortcut, service or opened once
    /// more. Only on the main thread
    static var used = false

    /// For applicationShouldTerminate
    static func answer() -> NSApplication.TerminateReply {
        guard stays(sender: sender(NSAppleEventManager.shared().currentAppleEvent),
                    used: used) else { return .terminateNow }
        Logger(subsystem: Bundle.main.bundleIdentifier ?? Identity.core, category: "quitting")
            .notice("Request of linkd refused, the app has been used since the start")
        return .terminateCancel
    }

    static func stays(sender: String, used: Bool) -> Bool {
        used && sender == Identity.actionsService
    }

    /// Program that sent the AppleEvent; empty without an event, for example when quitting through
    /// the menu
    static func sender(_ event: NSAppleEventDescriptor?) -> String {
        program(event?.attributeDescriptor(forKeyword: AEKeyword(keySenderPIDAttr))?
            .int32Value ?? 0)
    }

    /// Path of the program for a PID; empty if it does not exist
    static func program(_ pid: pid_t) -> String {
        var buffer = [CChar](repeating: 0, count: Int(MAXPATHLEN) * 4)
        guard pid > 0, proc_pidpath(pid, &buffer, UInt32(buffer.count)) > 0 else { return "" }
        return String(cString: buffer)
    }
}
