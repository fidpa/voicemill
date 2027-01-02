// main.swift - start of the menu bar shell for voicemill
//
// The shell calls the core in the bundle (Contents/Resources/voicemill) or the clone the hooks
// point to (Core.swift). The service uses the shared socket
// ~/Library/Caches/voicemill/speech_service.sock, which a clone and the hooks use as well. Built
// by app/build.sh with xcrun swiftc, without an Xcode project. Texts are in Texts.swift, names
// and paths in Identity.swift, the symbol in Symbol.swift, the menu in MenuBar.swift, the setup
// window in Setup.swift, the lowering of other sounds in Ducker.swift, the restart of Core Audio
// and the notification about it in CoreAudio.swift, the keyboard shortcuts in Hotkeys.swift and
// their window in HotkeysWindow.swift, the reading aloud of selected text in ReadSelection.swift,
// whether macOS may close the app in Quitting.swift.
import AppKit

final class AppDelegate: NSObject, NSApplicationDelegate {
    private let menu = MenuBar()

    func applicationDidFinishLaunching(_ notification: Notification) {
        menu.start()
        // If macOS starts the app for the service, it calls it right after this method
        NSApp.servicesProvider = menu.selectionReader
        // After the first start the entry is in the menus after 1 s this way, otherwise after 11 s
        // (measured on Stimmwerk on 2026-12-31 under macOS 27.3)
        NSUpdateDynamicServices()
    }

    /// Double click on the running app
    func applicationShouldHandleReopen(_ sender: NSApplication,
                                       hasVisibleWindows: Bool) -> Bool {
        Quitting.used = true
        menu.openedAgain()
        return true
    }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        Quitting.answer()
    }

    /// Stop the watch of the ducking and dissolve a tap; if the app ended without that, the
    /// tap ends with it, and the watch notices it by the parent process
    func applicationWillTerminate(_ notification: Notification) {
        menu.beforeEnd()
    }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.accessory)
app.run()
