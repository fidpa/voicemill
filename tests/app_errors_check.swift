// app_errors_check.swift - checks of setup, core, quitting, dialog and state of the Mac app,
// with the argument "ducker" those from ducker_check.swift
//
// Compiled and started by tests/test_app_errors.py, together with all sources of the app except
// main.swift. The menu never comes into being, the core is a fake in the directory of the program,
// and Identity.swift is a copy whose paths lie in the directory of the test. Windows come into being
// but do not reach the screen. Exit 0 if everything is right; one line per mismatch, the count at
// the end.
import AppKit
import SwiftUI

/// Shadows connect from Darwin in ServiceState.swift too: the other side has this long to close the
/// connection before the app writes
nonisolated(unsafe) var afterConnecting: UInt32 = 0
func connect(_ fd: Int32, _ address: UnsafePointer<sockaddr>, _ length: socklen_t) -> Int32 {
    let result = Darwin.connect(fd, address, length)
    if afterConnecting > 0 { usleep(afterConnecting) }
    return result
}

@main
enum Check {
    static var checked = 0, wrong = 0
    static let home = URL(fileURLWithPath: ProcessInfo.processInfo.environment["HOME"]!)

    static func equal<W: Equatable>(_ actual: W, _ wanted: W, _ what: String) {
        checked += 1
        if actual != wanted {
            wrong += 1
            print("WRONG: \(what): \(actual), expected \(wanted)")
        }
    }

    /// Lets the main thread run until the condition holds, at most deadline seconds
    @discardableResult
    static func wait(_ deadline: TimeInterval = 15, until condition: () -> Bool) -> Bool {
        let end = Date() + deadline
        while !condition() {
            guard Date() < end else { return false }
            RunLoop.main.run(mode: .default, before: Date() + 0.02)
        }
        return true
    }

    // MARK: Fake core

    /// Shell text that the fake core runs; $N is the number of the call, $* are the arguments
    static func behavior(_ text: String) {
        try? FileManager.default.removeItem(at: home.appendingPathComponent("calls"))
        try! text.write(to: home.appendingPathComponent("behavior"), atomically: true, encoding: .utf8)
    }
    static func calls() -> [String] {
        ((try? String(contentsOf: home.appendingPathComponent("calls"), encoding: .utf8)) ?? "")
            .split(separator: "\n").map(String.init)
    }
    /// The next call only when the previous one has arrived at the fake core; otherwise $N would be
    /// chance
    static func waitForCall(_ n: Int) {
        equal(wait { calls().count >= n }, true, "call \(n) arrived")
    }

    static func main() {
        // Line by line: after a hang it would otherwise not say how far it got
        setvbuf(stdout, nil, _IOLBF, 0)
        NSApplication.shared.setActivationPolicy(.prohibited)
        if CommandLine.arguments.contains("ducker") {
            duckerCheck()
        } else {
            appCheck()
        }
        print("\(checked) checked, \(wrong) wrong")
        exit(wrong == 0 ? 0 : 1)
    }

    static func appCheck() {
        windowsHide()
        planOvertaken()
        planSameInput()
        planErrorOvertaken()
        planNotThereYet()
        planSwitchFailed()
        planFailed()
        planRegister()
        setupFitsIntoTheWindow()
        setupReleasesTheModel()
        hookState()
        quitting()
        dialogLetsTheQueueRun()
        serviceClosesBefore()
    }

    /// NSWindow and NSApp show and activate nothing in this program
    static func windowsHide() {
        let nothing: @convention(block) (AnyObject, AnyObject?) -> Void = { _, _ in }
        let notActive: @convention(block) (AnyObject, Bool) -> Void = { _, _ in }
        method_setImplementation(
            class_getInstanceMethod(NSWindow.self, #selector(NSWindow.makeKeyAndOrderFront(_:)))!,
            imp_implementationWithBlock(nothing))
        method_setImplementation(
            class_getInstanceMethod(NSApplication.self,
                                    #selector(NSApplication.activate(ignoringOtherApps:)))!,
            imp_implementationWithBlock(notActive))
    }

    // MARK: Plan of the setup

    /// Answer with the switches as check value, so that it is visible which input it belongs to
    static let answer = #"echo "{\"check_value\": \"$*\", \"steps\": [], \"conflicts\": []}""#

    static func planOvertaken() {
        behavior(#"[ "$N" = 1 ] && sleep 0.6; "# + answer)
        let model = SetupModel()
        model.planFetch()
        waitForCall(1)
        model.announceWaiting = true
        model.planFetch()
        equal(model.checkValue, "", "locked until the plan for the switches is there")
        equal(wait { !model.checkValue.isEmpty }, true, "plan came")
        wait(1) { false }
        equal(model.checkValue.contains("--announce-waiting"), true, "the plan belongs to the switches")
        // The other way round: if only the old answer comes, it does not apply
        behavior(#"[ "$N" = 1 ] && sleep 0.3 || sleep 1.5; "# + answer)
        model.announceWaiting = false
        model.planFetch()
        waitForCall(1)
        model.display = true
        model.planFetch()
        waitForCall(2)
        wait(0.8) { false }
        equal(model.checkValue, "", "answer to old switches does not apply")
        equal(wait { model.checkValue.contains("--display") }, true, "the later one applies")
    }

    static func planSameInput() {
        behavior(##"[ "$N" = 1 ] && sleep 0.6; echo "{\"check_value\": \"Answer $N\"}""##)
        let model = SetupModel()
        model.planFetch()
        waitForCall(1)
        model.planFetch()
        equal(wait { model.checkValue == "Answer 2" }, true, "second answer came first")
        wait(1) { false }
        equal(model.checkValue, "Answer 2", "the older one does not overwrite it")
        // In the right order the first one applies already, otherwise the window would stay empty long
        behavior(##"sleep "0.$((N * 4))"; echo "{\"check_value\": \"Answer $N\"}""##)
        model.planFetch()
        waitForCall(1)
        model.planFetch()
        equal(wait { model.checkValue == "Answer 1" }, true, "the first one applies at once")
        equal(wait { model.checkValue == "Answer 2" }, true, "after that the second one")
    }

    static func planErrorOvertaken() {
        behavior(##"sleep "0.$((N * 4))"; [ "$N" = 1 ] && { echo '{"error": "not readable"}'; exit 1; }; echo '{"check_value": "there"}'"##)
        let model = SetupModel()
        model.planFetch()
        waitForCall(1)
        model.planFetch()
        equal(wait { model.message == "not readable" }, true, "the first plan fails")
        equal(wait { model.checkValue == "there" }, true, "the second one comes")
        equal(model.message, "", "the message of the first one is gone")
    }

    static func planNotThereYet() {
        behavior("sleep 0.3; " + answer)
        let model = SetupModel()
        model.planFetch()
        model.register(switching: false)
        model.register(switching: true)
        equal(model.working, false, "without a plan nothing registers")
        equal(wait { !model.checkValue.isEmpty }, true, "plan came after that")
        equal(calls().filter { $0.contains("--apply") }, [], "no writing without a check value")
    }

    static let conflict = #"{\"check_value\": \"first\", \"conflicts\": [\"other installation in /clone\"]}"#

    static func planSwitchFailed() {
        behavior(#"case "$*" in *--switch*) echo '{"error": "Switching does not work"}'; exit 1;; esac; echo ""#
                 + conflict + #""; exit 1"#)
        let model = SetupModel()
        model.planFetch()
        equal(wait { model.planMissing }, true, "failed switching offers Try again")
        equal(model.message, "Switching does not work", "and names the reason")
        model.register(switching: true)
        equal(calls().filter { $0.contains("--apply") }, [], "switching stays locked")
        // With conflicts a check value comes from the core too
        behavior(#"case "$*" in *--switch*) echo '{"check_value": "x", "conflicts": ["own file"]}'; exit 1;; esac; echo ""#
                 + conflict + #""; exit 1"#)
        model.planFetch()
        equal(wait { model.planMissing }, true, "conflict when switching")
        equal([model.message, model.checkValueSwitch], ["own file", ""], "names it and locks")
        // After that it works
        behavior(#"case "$*" in *--switch*) echo '{"check_value": "second"}'; exit;; esac; echo ""#
                 + conflict + #""; exit 1"#)
        model.planFetch()
        equal(wait { model.checkValueSwitch == "second" }, true, "Try again fetches both plans")
        equal(model.message, "", "without the old message")
        equal(model.planMissing, false, "and without Try again")
    }

    static func planFailed() {
        behavior(#"echo '{"error": "settings.json not readable"}'; exit 1"#)
        let model = SetupModel()
        model.planFetch()
        equal(wait { model.planMissing }, true, "failed plan offers Try again")
        equal(model.message, "settings.json not readable", "and names the reason")
    }

    static func planRegister() {
        behavior(answer)
        let model = SetupModel()
        var done = 0
        model.done = { done += 1 }
        model.planFetch()
        wait { !model.checkValue.isEmpty }
        let value = model.checkValue
        model.register(switching: false)
        model.register(switching: false)
        equal(wait { model.step == 4 }, true, "registered")
        equal(done, 1, "once")
        let written = calls().filter { $0.contains("--apply") }
        equal(written.count, 1, "a second Enter does not write again")
        equal(written.first?.contains("--apply \(value) --json"), true, "with the check value of the plan")
    }

    // MARK: Window of the setup

    /// Strip of the window from the top (or from the bottom) as a picture
    static func strip(_ model: SetupModel, top: Bool) -> Data {
        let view = NSHostingView(rootView: SetupView(model: model) {})
        view.appearance = NSAppearance(named: .aqua)
        view.frame = NSRect(origin: .zero, size: SetupView.size)
        let window = NSWindow(contentRect: view.frame, styleMask: [.titled], backing: .buffered,
                              defer: false)
        window.isReleasedWhenClosed = false
        window.contentView = view
        view.layoutSubtreeIfNeeded()
        wait(0.2) { false }
        let picture = view.bitmapImageRepForCachingDisplay(in: view.bounds)!
        view.cacheDisplay(in: view.bounds, to: picture)
        if let dir = ProcessInfo.processInfo.environment["PICTURES"], top {
            let name = "step\(model.step)\(model.message.isEmpty ? "" : "-full").png"
            try! picture.representation(using: .png, properties: [:])!
                .write(to: URL(fileURLWithPath: dir).appendingPathComponent(name))
        }
        let height = picture.pixelsHigh * 45 / Int(view.frame.height)
        let start = top ? 0 : (picture.pixelsHigh - height) * picture.bytesPerRow
        return Data(bytes: picture.bitmapData! + start, count: height * picture.bytesPerRow)
    }

    static func setupFitsIntoTheWindow() {
        behavior("echo '{}'")
        let empty = Data(count: 0)
        for step in 0...4 {
            let model = SetupModel()
            model.step = step
            let picture = strip(model, top: true)
            equal(picture != empty && Set(picture).count > 8, true, "step \(step): header is drawn")
        }
        let model = SetupModel()
        model.step = 3
        let header = strip(model, top: true), footer = strip(model, top: false)
        // More than fits into the window
        model.voiceNotice = String(repeating: "The voice is not saved. ", count: 6)
        model.message = (1...12).map { "Line \($0) of the message" }.joined(separator: "\n")
        equal(strip(model, top: true) == header, true, "header stays when the content is higher")
        equal(strip(model, top: false) == footer, true, "so do the buttons below")
    }

    static func setupReleasesTheModel() {
        final class Weak { weak var model: SetupModel?; init(_ m: SetupModel?) { model = m } }
        behavior("echo '{}'")
        var models: [Weak] = []
        for _ in 0..<5 {
            autoreleasepool {
                let setup = SetupWindow()
                setup.show {}
                let window = NSApp.windows.first { $0.title == Texts.windowTitle }
                let content = window?.contentViewController as? NSHostingController<SetupView>
                models.append(Weak(content?.rootView.model))
                equal(models.last?.model != nil, true, "window has a model")
                window?.close()
                window?.title = ""
                window?.contentViewController = nil
            }
            wait(0.1) { false }
        }
        wait(3) { models.allSatisfy { $0.model == nil } }
        equal(models.filter { $0.model != nil }.count, 0, "models after the closing")
    }

    // MARK: Which core applies

    static func hookState() {
        func state(_ out: String, error: String = "", rc: Int32 = 1) -> HookState {
            HookState(Run(rc: rc, out: out, error: error))
        }
        let clone = home.appendingPathComponent("clone")
        let script = clone.appendingPathComponent(Identity.hookScript).path
        let previous = Core(dir: clone, python: clone, inBundle: false)

        let none = state(#"{"hooks_core": [], "lines": []}"#)
        equal(none, .known([]), "no hooks registered")
        equal(none.core(previous: previous), .bundle, "then the bundle speaks")
        equal(none.reason, nil, "that is no error")

        let one = state(#"{"hooks_core": ["\#(script)"]}"#)
        equal(one.core(previous: .bundle).dir.path, clone.path, "one installation: its core")
        equal(state(#"{"hooks_core": ["/a/b/c/d", "/e/f/g/h"]}"#).core(previous: previous), .bundle, "two")
        equal(state(#"{"hooks_core": ["/gone/b/c/d"]}"#).core(previous: previous), .bundle, "without Python")

        let broken = state(#"{"hooks_core": null, "lines": [{"area": "Hooks", "level": "ok", "text": "there"}, {"area": "Hooks", "level": "error", "text": "settings.json not readable"}]}"#)
        equal(broken, .unknown("settings.json not readable"), "unreadable is not empty")
        equal(broken.core(previous: previous), previous, "the previous core stays")
        equal(state("", error: "Traceback\nImportError: x"), .unknown("ImportError: x"),
              "failed check")
        equal(state("", error: "no program", rc: Run.notStarted).reason, "no program",
              "not started")

        let lines: [String: Any] = ["lines": []]
        equal([true, false].map { none.settingsApply(lines, read: $0) }, [true, true],
              "readable: voice and tempo apply")
        equal([true, false].map { broken.settingsApply(lines, read: $0) }, [false, true],
              "unreadable: only if nothing has been read yet")
        equal(broken.settingsApply([:], read: false), false, "without lines a choice in the menu stays")

        func due(_ s: HookState, shown: Bool = false, action: Bool = false,
                 opened: Bool = false) -> Bool {
            s.setupDue(shown: shown, actionCalled: action, opened: opened)
        }
        equal(due(none), true, "first start without hooks: set up")
        equal(due(broken), false, "unreadable: not")
        equal(due(one), false, "registered: not")
        equal(due(none, shown: true), false, "already shown: not")
        equal(due(none, action: true), false, "started by an action: not")
        equal(due(none, action: true, opened: true), true, "opened by the user after that: set up")
        equal(due(none, shown: true, opened: true), false, "opened, but already shown")
    }

    // MARK: Quitting

    static func quitting() {
        let linkd = "/usr/libexec/linkd"
        equal(Quitting.stays(sender: linkd, used: true), true, "used: stays open")
        equal(Quitting.stays(sender: linkd, used: false), false, "only an action: closes")
        for other in ["", "/sbin/launchd", "/usr/bin/osascript", "/tmp/usr/libexec/linkd"] {
            equal(Quitting.stays(sender: other, used: true), false, "quitting by \"\(other)\" counts")
        }
        equal(Quitting.sender(nil), "", "quitting through the menu has no sender")
        equal(Quitting.answer() == .terminateNow, true, "without an event the app ends")
        let event = NSAppleEventDescriptor(
            eventClass: AEEventClass(kCoreEventClass), eventID: AEEventID(kAEQuitApplication),
            targetDescriptor: nil, returnID: AEReturnID(kAutoGenerateReturnID),
            transactionID: AETransactionID(kAnyTransactionID))
        equal(Quitting.sender(event), "", "event without a sender")
        // macOS sets the sender itself, it cannot be entered by hand; here therefore only the way
        // from the PID to the program
        equal(Quitting.program(getpid()), home.appendingPathComponent("check").path,
              "program of the sender")
        equal(Quitting.program(0), "", "without a PID")

        let board = NSPasteboard(name: NSPasteboard.Name("voicemill-app-errors"))
        defer { board.releaseGlobally() }
        board.clearContents()
        Quitting.used = false
        var sentence: NSString = ""
        SelectionReader(notice: { _ in }, setUp: {}, focus: FocusReturn(target: { nil }))
            .readSelection(board, userData: nil, error: &sentence)
        equal(Quitting.used, true, "the service counts as used")
    }

    // MARK: Dialog and socket

    static func dialogLetsTheQueueRun() {
        var open = false, meanwhile = false, closed = false
        DispatchQueue.main.async {
            Dialog.open {
                open = true
                // Stands for runModal: a RunLoop of its own until the user closes
                meanwhile = wait(2) { closed }
            }
        }
        DispatchQueue.global().asyncAfter(deadline: .now() + 0.3) {
            DispatchQueue.main.async { closed = true }
        }
        equal(wait { open && closed }, true, "the dialog opened")
        equal(meanwhile, true, "results arrive while the dialog is open")
    }

    /// If the program ends here with signal 13, SO_NOSIGPIPE is missing
    static func serviceClosesBefore() {
        let dir = Identity.serviceDir
        try! FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let fd = socket(AF_UNIX, SOCK_STREAM, 0)
        var address = sockaddr_un()
        address.sun_family = sa_family_t(AF_UNIX)
        let path = dir.appendingPathComponent(Identity.socketFile).path
        precondition(path.utf8.count < MemoryLayout.size(ofValue: address.sun_path), "path too long")
        withUnsafeMutableBytes(of: &address.sun_path) { $0.copyBytes(from: path.utf8) }
        let bound = withUnsafePointer(to: &address) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                bind(fd, $0, socklen_t(MemoryLayout<sockaddr_un>.size))
            }
        }
        equal([bound, listen(fd, 4)], [0, 0], "fake service listens")
        afterConnecting = 200_000
        defer { afterConnecting = 0; close(fd) }
        DispatchQueue.global().async { close(accept(fd, nil, nil)) }
        var reply: [String: Any]?? = nil
        ServiceState.status { reply = .some($0) }
        equal(wait { reply != nil }, true, "status came back")
        equal(reply! == nil, true, "without an answer of the service")
    }
}
