// hotkeys_check.swift - checks for app/Sources/voicemill/Hotkeys.swift
//
// Compiled and started by tests/test_hotkeys_app.py, together with Hotkeys.swift, Identity.swift
// and Texts.swift. The side of macOS is a fake: no run registers a real shortcut. What it replaces
// (RegisterEventHotKey, the list of the shortcuts of macOS) only the running app shows. Exit 0 if
// everything is right; one line per mismatch, the count at the end.
import Carbon.HIToolbox
import Foundation

final class Fake: HotkeyRegistration {
    var pressed: ((HotkeyCommand) -> Void)?
    var registered: [HotkeyCommand: Hotkey] = [:]
    var foreign: [Hotkey] = []
    var system: [Hotkey] = []

    func register(_ hotkey: Hotkey, for command: HotkeyCommand) -> OSStatus {
        if foreign.contains(hotkey) { return -9878 }
        registered[command] = hotkey
        return 0
    }
    func unregister(_ command: HotkeyCommand) { registered[command] = nil }
    func fromMacOS() -> [Hotkey] { system }
}

@main
enum Check {
    static var checked = 0, wrong = 0

    static func equal<W: Equatable>(_ actual: W, _ wanted: W, _ what: String) {
        checked += 1
        if actual != wanted {
            wrong += 1
            print("WRONG: \(what): \(actual), expected \(wanted)")
        }
    }

    // Numbers instead of the names from Carbon, so that a mixed-up name stands out
    static let cmd: UInt32 = 256, shift: UInt32 = 512, option: UInt32 = 2048, ctrl: UInt32 = 4096
    static func k(_ key: UInt32, _ modifiers: UInt32) -> Hotkey {
        Hotkey(key: key, modifiers: modifiers)
    }
    static let s: UInt32 = 1, c: UInt32 = 8, t: UInt32 = 17, p: UInt32 = 35, l: UInt32 = 37
    static let f5: UInt32 = 96, esc: UInt32 = 53, back: UInt32 = 51
    static let three = cmd | option | ctrl
    static let suggestions: [HotkeyCommand: Hotkey] = [
        .stop: k(1, 6400), .pause: k(35, 6400), .replay: k(15, 6400), .mute: k(46, 6400),
    ]

    static func main() {
        let name = CommandLine.arguments[1]  // path: that way the file stays in the directory of the test
        func fresh() -> UserDefaults {
            UserDefaults.standard.removePersistentDomain(forName: name)
            return UserDefaults(suiteName: name)!
        }
        func model(_ d: UserDefaults, _ a: Fake) -> Hotkeys {
            let m = Hotkeys(store: d, registration: a)
            m.start { _ in }
            return m
        }
        switching(fresh(), model)
        recording(fresh(), model)
        taken(fresh(), model)
        storedValues(fresh(), model)
        display()
        UserDefaults.standard.removePersistentDomain(forName: name)
        print("\(checked) checked, \(wrong) wrong")
        exit(wrong == 0 && checked > 0 ? 0 : 1)
    }

    typealias Build = (UserDefaults, Fake) -> Hotkeys

    static func switching(_ d: UserDefaults, _ model: Build) {
        let a = Fake()
        let m = Hotkeys(store: d, registration: a)
        var came: [HotkeyCommand] = []
        m.start { came.append($0) }
        equal(m.on, false, "off by default")
        equal(m.assignment, suggestions, "suggestions")
        equal(a.registered, [:], "switched off registers nothing")
        m.turn(true)
        equal(a.registered, suggestions, "switched on registers all")
        a.pressed?(.mute)
        equal(came, [.mute], "key press arrives")
        equal(model(d, Fake()).on, true, "switch survives the restart")
        m.turn(false)
        equal(a.registered, [:], "switching off unregisters all")
    }

    static func recording(_ d: UserDefaults, _ model: Build) {
        let a = Fake()
        let m = model(d, a)
        m.press(k(t, three))
        equal(m.assignment, suggestions, "without recording a key changes nothing")
        m.turn(true)
        m.record(.stop)
        equal(a.registered, [:], "no shortcut applies while recording")
        for (hotkey, what) in [(k(c, cmd), "⌘C"), (k(l, option), "⌥L"), (k(s, 0), "S"),
                               (k(s, shift), "⇧S"), (k(s, shift | cmd), "⇧⌘S")] {
            m.press(hotkey)
            equal(m.refused, .tooFewModifiers, "\(what) refused")
        }
        m.press(k(p, three))
        equal(m.refused, .duplicate(.pause), "duplicate")
        a.system = [k(t, three)]
        m.press(k(t, three))
        equal(m.refused, .fromMacOS, "shortcut of macOS")
        a.system = []
        a.foreign = [k(t, three)]
        m.press(k(t, three))
        equal(m.refused, .taken, "taken by another program")
        equal(m.recording, .stop, "after a refusal the recording goes on")
        equal(m.assignment, suggestions, "what was refused changes nothing")
        a.foreign = []
        m.press(k(t, three))
        var wanted = suggestions
        wanted[.stop] = k(t, three)
        equal(m.recording, nil, "recording over")
        equal(a.registered, wanted, "new shortcut applies at once")
        equal(model(d, Fake()).assignment, wanted, "new shortcut survives the restart")

        m.record(.pause)
        m.press(k(esc, 0))
        equal(m.recording, nil, "⎋ ends")
        equal(a.registered, wanted, "⎋ changes nothing")
        m.record(.pause)
        m.press(k(s, ctrl | option))
        wanted[.pause] = k(s, ctrl | option)
        equal(a.registered, wanted, "two modifier keys are enough")
        m.record(.pause)
        m.press(k(f5, 0))
        wanted[.pause] = k(f5, 0)
        equal(a.registered, wanted, "function key alone")
        m.record(.pause)
        m.press(k(back, 0))
        wanted[.pause] = nil
        equal(a.registered, wanted, "⌫ removes")
        equal(model(d, Fake()).assignment, wanted, "removed stays removed")

        m.turn(false)
        m.record(.replay)
        m.press(k(f5, 0))
        equal(m.assignment[.replay], k(f5, 0), "can be chosen while switched off")
        equal(a.registered, [:], "the trial does not stay registered")
        m.suggestionsRestore()
        equal(m.assignment, suggestions, "suggestions back")
        equal(model(d, Fake()).assignment, suggestions, "after the restart too")
    }

    static func taken(_ d: UserDefaults, _ model: Build) {
        let a = Fake()
        a.foreign = [k(s, three)]
        a.system = [k(p, three)]
        let m = model(d, a)
        m.turn(true)
        equal(m.errors, [.stop: .taken, .pause: .fromMacOS], "what is taken stands there as an error")
        equal(Set(a.registered.keys), [.replay, .mute], "the others apply")
        a.foreign = []
        a.system = []
        m.reconcile()
        equal(m.errors, [:], "free again")
        equal(a.registered, suggestions, "after that all apply")
    }

    static func storedValues(_ d: UserDefaults, _ model: Build) {
        d.set(true, forKey: "hotkeysOn")
        d.set(["stop": "broken", "pause": [-1, 6400], "replay": [8, 256], "mute": [46, 6400]],
              forKey: "hotkeysAssignment")
        let a = Fake()
        let m = model(d, a)
        equal(m.assignment, [.replay: k(c, cmd), .mute: k(46, three)], "the unreadable does not apply")
        equal(m.errors, [.replay: .tooFewModifiers], "⌘C not by hand either")
        equal(a.registered, [.mute: k(46, three)], "only the valid applies")
    }

    static func display() {
        equal(k(s, three).display, "⌃⌥⌘S", "letter")
        equal(k(f5, shift | ctrl).display, "⌃⇧F5", "order and function key")
        equal(k(49, three).display, "⌃⌥⌘Space", "space bar")
        equal(k(87, three).display, "⌃⌥⌘5 (keypad)", "keypad")
        equal(Hotkey.upper("\u{DF}"), "\u{DF}", "the sharp s does not become SS")
        equal(Hotkey.upper("\u{FC}"), "\u{DC}", "umlaut upper case")
    }
}
