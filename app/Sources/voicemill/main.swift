// main.swift - start of the menu bar shell for voicemill
//
// The shell calls the core in the bundle (Contents/Resources/voicemill) or the clone the hooks
// point to (Core.swift). The service uses the shared socket
// ~/Library/Caches/voicemill/speech_service.sock, which a clone and the hooks use as well. Built
// by app/build.sh with xcrun swiftc, without an Xcode project. Texts are in Texts.swift, names
// and paths in Identity.swift, the symbol in Symbol.swift, the menu in MenuBar.swift, the setup
// window in Setup.swift, the lowering of other sounds in Ducker.swift, the restart of Core Audio
// and the notification about it in CoreAudio.swift, the keyboard shortcuts in Hotkeys.swift and
// their window in HotkeysWindow.swift.
import AppKit

final class AppDelegate: NSObject, NSApplicationDelegate {
    private let menu = MenuBar()

    func applicationDidFinishLaunching(_ notification: Notification) {
        menu.start()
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
