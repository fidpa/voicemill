// ReadSelection.swift - read selected text from another program aloud, through the services of macOS
//
// NSServices in app/Info.plist registers the entry "Read aloud with voicemill"; macOS then calls
// readSelection(_:userData:error:) and starts the app for it if it is not running. What happens to
// the text is decided by the core (speak.sh --selected). With an open menu or dialog of the app the
// call arrives only after it is closed, the other program does not wait for that (measured on
// Stimmwerk on 2026-12-31 under macOS 27.3).
import AppKit
import UserNotifications

/// Receives the service (NSApp.servicesProvider)
final class SelectionReader: NSObject {
    private let notice: (String) -> Void
    private let setUp: () -> Void
    private let focus: FocusReturn
    private let confirm: () -> Void
    /// The last call. Only one ever runs, so that the service sees the clicks in their order; a new
    /// one aborts one that is still waiting
    private(set) var call: Task<Void, Never>?
    /// The text the service has not accepted yet; only on the main thread
    private var underWay: String?

    /// notice gets the reason when nothing sounds; setUp comes when the models are missing; confirm
    /// when the model has to load first: without a sign one would click again, and that ends the
    /// reading. All three on the main thread
    init(notice: @escaping (String) -> Void, setUp: @escaping () -> Void,
         focus: FocusReturn = FocusReturn(),
         confirm: @escaping () -> Void = SelectionReader.sound) {
        self.notice = notice
        self.setUp = setUp
        self.focus = focus
        self.confirm = confirm
    }

    /// The name stands as NSMessage in Info.plist. Returns right away: the other program would
    /// otherwise wait that long. The pasteboard is valid only during the call
    @objc func readSelection(_ board: NSPasteboard, userData: String?,
                             error: AutoreleasingUnsafeMutablePointer<NSString>) {
        focus.remember()
        Quitting.used = true
        SelectionState.shared.actionBegins()
        let text = board.string(forType: .string) ?? ""
        guard !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
            return notice(Texts.readingWithoutText)
        }
        let before = call
        before?.cancel()
        // The same text once more ends it. If it is still under way, the service cannot recognize
        // that: the abort takes it back, and the second click sends nothing
        guard text != underWay else {
            underWay = nil
            return
        }
        underWay = text
        call = Task.detached { [weak self, notice, setUp, focus, confirm] in
            await before?.value
            do {
                if try await ActionsRun.speak(text, wait: false, selected: true) {
                    await MainActor.run { confirm() }
                }
            } catch let error as ActionError {
                await MainActor.run {
                    guard error.sentence == Texts.actionModelsMissing else { return notice(error.sentence) }
                    // The window of the setup is to stay in front
                    focus.discard()
                    setUp()
                }
            } catch {
                // CancellationError: the next click has superseded it
            }
            await MainActor.run { [weak self] in self?.arrived(text) }
        }
    }

    private static func sound() {
        let sound = NSSound(named: Identity.selectedSound)
        sound?.volume = Identity.selectedSoundVolume
        sound?.play()
    }

    private func arrived(_ text: String) {
        if underWay == text { underWay = nil }
    }
}

/// Gives the focus back to the program in which the text is selected. macOS brings this app to the
/// front for the service and leaves it there: keys and scrolling then went nowhere (measured on
/// Stimmwerk on 2026-12-31 under macOS 27.3, the app is active 1 to 3 ms after the call)
final class FocusReturn {
    /// After that a note no longer applies. Otherwise it would take the focus from the next window
    /// of this app if macOS for once does not bring it to the front for the service
    static let deadline: TimeInterval = 1

    private let center: NotificationCenter
    private let active: () -> Bool
    private let target: () -> (() -> Void)?
    private var observer: NSObjectProtocol?

    init(center: NotificationCenter = .default,
         active: @escaping () -> Bool = { NSApp?.isActive ?? false },
         target: @escaping () -> (() -> Void)? = FocusReturn.programBefore) {
        self.center = center
        self.active = active
        self.target = target
    }

    /// When the service is called, on the main thread
    func remember() {
        discard()
        guard let back = target() else { return }
        if active() { return back() }
        let until = Date() + Self.deadline
        observer = center.addObserver(forName: NSApplication.didBecomeActiveNotification,
                                      object: nil, queue: nil) { [weak self] _ in
            self?.discard()
            if Date() < until { back() }
        }
    }

    func discard() {
        if let observer { center.removeObserver(observer) }
        observer = nil
    }

    /// The menu bar still belongs to the program before, because this app has none of its own
    /// (.accessory)
    static func programBefore() -> (() -> Void)? {
        guard let before = NSWorkspace.shared.menuBarOwningApplication, before != .current else {
            return nil
        }
        return {
            NSApp.yieldActivation(to: before)
            before.activate(from: .current, options: [])
        }
    }
}

/// Shows a notice as a notification. A dialog would take the focus from the program in which the
/// user is reading
final class SelectionNotice {
    private var open: String?

    func show(_ sentence: String) {
        let center = UNUserNotificationCenter.current()
        // macOS asks only the first time, after that the answer comes at once
        center.requestAuthorization(options: [.alert]) { allowed, _ in
            guard allowed else { return self.withoutNotification(sentence) }
            let content = UNMutableNotificationContent()
            content.title = Texts.readingNot
            content.body = sentence
            center.add(UNNotificationRequest(identifier: Identity.selectedNotice,
                                             content: content, trigger: nil)) { error in
                if error != nil { self.withoutNotification(sentence) }
            }
        }
    }

    /// The status line then names the reason the next time the menu opens
    private func withoutNotification(_ sentence: String) {
        DispatchQueue.main.async {
            NSSound.beep()
            self.open = sentence
        }
    }

    /// The notice that no notification showed, once
    func fetch() -> String? {
        defer { open = nil }
        return open
    }
}
