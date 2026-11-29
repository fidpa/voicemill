// main.swift - menu bar shell for voicemill
//
// Calls speak.sh from the core in the bundle (Contents/Resources/voicemill). The service uses the
// shared socket ~/Library/Caches/voicemill/speech_service.sock, which a clone and the hooks use as
// well. Built by app/build.sh with xcrun swiftc, without an Xcode project. Texts are in
// Texts.swift, names in Identity.swift, the symbol in Symbol.swift.
import AppKit

final class AppDelegate: NSObject, NSApplicationDelegate {
    private var item: NSStatusItem!
    private let res = Bundle.main.resourceURL!

    private var speakSh: String {
        res.appendingPathComponent(Identity.core).appendingPathComponent(Identity.speakScript).path
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        item.button?.image = Symbol.organPipes()
        let menu = NSMenu()
        menu.addItem(NSMenuItem(title: Texts.speakSample, action: #selector(sample), keyEquivalent: "p"))
        menu.addItem(NSMenuItem(title: Texts.quitService, action: #selector(quitService), keyEquivalent: ""))
        menu.addItem(.separator())
        menu.addItem(NSMenuItem(title: Texts.quitApp, action: #selector(quit), keyEquivalent: "q"))
        menu.items.forEach { $0.target = self }
        item.menu = menu
    }

    private func speak(_ args: [String]) {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/bash")
        p.arguments = [speakSh] + args
        do { try p.run() } catch { NSLog("\(Texts.startFailed): \(error)") }
    }

    @objc private func sample() {
        speak(["--wait", "-v", Identity.sampleVoice, "-t", Identity.sampleTempo,
               "--louder", Identity.sampleLouder, Texts.sampleSentence])
    }

    @objc private func quitService() { speak(["--quit"]) }

    @objc private func quit() {
        NSApp.terminate(nil)
    }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.accessory)
app.run()
