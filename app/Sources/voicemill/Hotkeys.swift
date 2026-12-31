// Hotkeys.swift - system-wide keyboard shortcuts for stop, pause, replay and mute
//
// They are registered with RegisterEventHotKey from Carbon: that needs no permission in the System
// Settings, and the key press also arrives while T3 Code is in front, which swallows the keyboard
// shortcuts of the Shortcuts app (measured on Stimmwerk on 2026-12-30 under macOS 27.3.1).
// MenuBar.swift decides what a shortcut does; the window is in HotkeysWindow.swift.
//
// Registered exclusively: otherwise two programs would react to the same key press, and "Mute" would
// undo itself. A program that uses the same shortcut without this option gets nothing and does not
// notice; the app cannot detect it either (measured, see above). That is why the shortcuts are off by
// default.
import Carbon.HIToolbox
import Combine
import Foundation

/// Command behind a shortcut. The raw value stands in the UserDefaults
enum HotkeyCommand: String, CaseIterable {
    case stop, pause, replay, mute

    var title: String {
        switch self {
        case .stop: return Texts.stop
        case .pause: return Texts.pauseAndResume
        case .replay: return Texts.replay
        case .mute: return Texts.mute
        }
    }

    /// Initial letters
    var suggestion: Hotkey {
        let key: Int
        switch self {
        case .stop: key = kVK_ANSI_S
        case .pause: key = kVK_ANSI_P
        case .replay: key = kVK_ANSI_R
        case .mute: key = kVK_ANSI_M
        }
        return Hotkey(key: UInt32(key), modifiers: UInt32(controlKey | optionKey | cmdKey))
    }
}

/// Key (virtual code, that is the place on the keyboard) and modifier keys in the counting of
/// Carbon
struct Hotkey: Equatable {
    let key: UInt32
    let modifiers: UInt32

    static let allModifiers = UInt32(controlKey | optionKey | shiftKey | cmdKey)

    private static let functionKeys = [
        kVK_F1, kVK_F2, kVK_F3, kVK_F4, kVK_F5, kVK_F6, kVK_F7, kVK_F8, kVK_F9, kVK_F10, kVK_F11,
        kVK_F12, kVK_F13, kVK_F14, kVK_F15, kVK_F16, kVK_F17, kVK_F18, kVK_F19, kVK_F20,
    ]
    private static let names: [Int: String] = [
        kVK_Space: Texts.spaceBar, kVK_Return: "↩", kVK_ANSI_KeypadEnter: "⌅", kVK_Tab: "⇥",
        kVK_Delete: "⌫", kVK_ForwardDelete: "⌦", kVK_Escape: "⎋", kVK_LeftArrow: "←",
        kVK_RightArrow: "→", kVK_UpArrow: "↑", kVK_DownArrow: "↓", kVK_Home: "↖", kVK_End: "↘",
        kVK_PageUp: "⇞", kVK_PageDown: "⇟",
    ]
    private static let keypad = [
        kVK_ANSI_Keypad0, kVK_ANSI_Keypad1, kVK_ANSI_Keypad2, kVK_ANSI_Keypad3, kVK_ANSI_Keypad4,
        kVK_ANSI_Keypad5, kVK_ANSI_Keypad6, kVK_ANSI_Keypad7, kVK_ANSI_Keypad8, kVK_ANSI_Keypad9,
        kVK_ANSI_KeypadDecimal, kVK_ANSI_KeypadMultiply, kVK_ANSI_KeypadPlus,
        kVK_ANSI_KeypadDivide, kVK_ANSI_KeypadMinus, kVK_ANSI_KeypadEquals,
    ]

    /// The shortcut applies in every program. With only one modifier key it would take commands like
    /// ⌘C away there and with ⌥ characters like @; without a modifier only a function key works
    var enoughModifiers: Bool {
        Hotkey.functionKeys.contains(Int(key))
            || [controlKey, optionKey, cmdKey].filter { modifiers & UInt32($0) != 0 }.count >= 2
    }

    /// "⌃⌥⌘S", in the order of the menus of macOS
    var display: String {
        let signs = [(controlKey, "⌃"), (optionKey, "⌥"), (shiftKey, "⇧"), (cmdKey, "⌘")]
            .filter { modifiers & UInt32($0.0) != 0 }.map(\.1).joined()
        return signs + keyName
    }

    private var keyName: String {
        if let name = Hotkey.names[Int(key)] { return name }
        if let number = Hotkey.functionKeys.firstIndex(of: Int(key)) {
            return "F\(number + 1)"
        }
        guard let char = Hotkey.char(key) else { return Texts.keyNumber(key) }
        return Hotkey.keypad.contains(Int(key)) ? Texts.keypad(char)
            : Hotkey.upper(char)
    }

    /// As on the key: the German sharp s stays, because it would become two S
    static func upper(_ char: String) -> String {
        let upper = char.uppercased()
        return upper.count == char.count ? upper : char
    }

    /// Character of the key in the keyboard layout that is set; nil if it has none
    private static func char(_ key: UInt32) -> String? {
        guard let source = TISCopyCurrentASCIICapableKeyboardLayoutInputSource()?
                .takeRetainedValue(),
              let raw = TISGetInputSourceProperty(source, kTISPropertyUnicodeKeyLayoutData)
        else { return nil }
        let data = Unmanaged<CFData>.fromOpaque(raw).takeUnretainedValue() as Data
        var dead: UInt32 = 0, length = 0
        var buffer = [UniChar](repeating: 0, count: 4)
        let status = data.withUnsafeBytes { bytes -> OSStatus in
            guard let layout = bytes.bindMemory(to: UCKeyboardLayout.self).baseAddress
            else { return OSStatus(paramErr) }
            return UCKeyTranslate(layout, UInt16(key), UInt16(kUCKeyActionDisplay), 0,
                                  UInt32(LMGetKbdType()), OptionBits(kUCKeyTranslateNoDeadKeysMask),
                                  &dead, buffer.count, &length, &buffer)
        }
        guard status == noErr, length > 0 else { return nil }
        let text = String(utf16CodeUnits: buffer, count: length)
            .trimmingCharacters(in: .whitespacesAndNewlines.union(.controlCharacters))
        return text.isEmpty ? nil : text
    }
}

/// Why a shortcut does not work
enum HotkeyError: Equatable {
    case tooFewModifiers
    case duplicate(HotkeyCommand)
    case fromMacOS
    /// Another program has registered it exclusively
    case taken
    case rejected(OSStatus)

    var text: String {
        switch self {
        case .tooFewModifiers: return Texts.hotkeyTooFew
        case .duplicate(let command): return Texts.hotkeyDuplicate(command.title)
        case .fromMacOS: return Texts.hotkeyFromMacOS
        case .taken: return Texts.hotkeyTaken
        case .rejected(let status): return Texts.hotkeyRejected(status)
        }
    }
}

/// The side of macOS; a fake in the test, so that no run registers real shortcuts
protocol HotkeyRegistration: AnyObject {
    var pressed: ((HotkeyCommand) -> Void)? { get set }
    func register(_ hotkey: Hotkey, for command: HotkeyCommand) -> OSStatus
    func unregister(_ command: HotkeyCommand)
    /// Shortcuts of macOS that are on (System Settings > Keyboard > Keyboard Shortcuts)
    func fromMacOS() -> [Hotkey]
}

/// Switch, assignment and registration of the four shortcuts
final class Hotkeys: ObservableObject {
    @Published private(set) var on: Bool
    /// Without an entry the command has no shortcut
    @Published private(set) var assignment: [HotkeyCommand: Hotkey]
    /// Shortcuts that do not apply although the switch is on, and why
    @Published private(set) var errors: [HotkeyCommand: HotkeyError] = [:]
    /// Command whose shortcut the window is recording right now
    @Published private(set) var recording: HotkeyCommand?
    /// Why the keys pressed last do not work; the recording then goes on
    @Published private(set) var refused: HotkeyError?

    private let store: UserDefaults
    private let registration: HotkeyRegistration

    init(store: UserDefaults, registration: HotkeyRegistration) {
        self.store = store
        self.registration = registration
        on = store.bool(forKey: Identity.hotkeysOn)
        assignment = Hotkeys.stored(store)
    }

    func start(_ pressed: @escaping (HotkeyCommand) -> Void) {
        registration.pressed = pressed
        reconcile()
    }

    /// Stored per command is [key, modifier keys], empty for "no shortcut". If the command is
    /// missing, the suggestion applies
    private static func stored(_ store: UserDefaults) -> [HotkeyCommand: Hotkey] {
        let values = store.dictionary(forKey: Identity.hotkeysAssignment) ?? [:]
        var assignment: [HotkeyCommand: Hotkey] = [:]
        for command in HotkeyCommand.allCases {
            guard let value = values[command.rawValue] else {
                assignment[command] = command.suggestion
                continue
            }
            let numbers = (value as? [Int] ?? []).compactMap { UInt32(exactly: $0) }
            if numbers.count == 2 {
                assignment[command] = Hotkey(key: numbers[0], modifiers: numbers[1])
            }
        }
        return assignment
    }

    private func save() {
        var values: [String: [Int]] = [:]
        for command in HotkeyCommand.allCases {
            values[command.rawValue] = assignment[command].map { [Int($0.key), Int($0.modifiers)] } ?? []
        }
        store.set(values, forKey: Identity.hotkeysAssignment)
    }

    /// Register all shortcuts anew. While recording none applies, otherwise a press of an own
    /// shortcut would find its way to the command instead of into the window
    func reconcile() {
        HotkeyCommand.allCases.forEach(registration.unregister)
        var new: [HotkeyCommand: HotkeyError] = [:]
        if on && recording == nil {
            for command in HotkeyCommand.allCases {
                guard let hotkey = assignment[command] else { continue }
                new[command] = check(hotkey, for: command) ?? register(hotkey, for: command)
            }
        }
        if new != errors { errors = new }
    }

    /// What can be said without registering
    private func check(_ hotkey: Hotkey, for command: HotkeyCommand) -> HotkeyError? {
        if !hotkey.enoughModifiers { return .tooFewModifiers }
        if let other = HotkeyCommand.allCases.first(where: {
            $0 != command && assignment[$0] == hotkey
        }) { return .duplicate(other) }
        return registration.fromMacOS().contains(hotkey) ? .fromMacOS : nil
    }

    private func register(_ hotkey: Hotkey, for command: HotkeyCommand) -> HotkeyError? {
        let status = registration.register(hotkey, for: command)
        if status == noErr { return nil }
        return status == OSStatus(eventHotKeyExistsErr) ? .taken : .rejected(status)
    }

    // MARK: Operation in the window

    func turn(_ value: Bool) {
        on = value
        store.set(value, forKey: Identity.hotkeysOn)
        reconcile()
    }

    func record(_ command: HotkeyCommand) {
        recording = command
        refused = nil
        reconcile()
    }

    func recordingEnd() {
        guard recording != nil else { return }
        recording = nil
        refused = nil
        reconcile()
    }

    /// Key press while recording: ⎋ cancels, ⌫ clears, everything else becomes the shortcut if it
    /// works. The trial registers it briefly, also with the switch off
    func press(_ hotkey: Hotkey) {
        guard let command = recording else { return }
        if hotkey.modifiers == 0 && Int(hotkey.key) == kVK_Escape { return recordingEnd() }
        if hotkey.modifiers == 0 && Int(hotkey.key) == kVK_Delete { return clear(command) }
        if let reason = check(hotkey, for: command) ?? register(hotkey, for: command) {
            refused = reason
            return
        }
        assignment[command] = hotkey
        save()
        recordingEnd()
    }

    func clear(_ command: HotkeyCommand) {
        assignment[command] = nil
        save()
        recording = nil
        refused = nil
        reconcile()
    }

    func suggestionsRestore() {
        store.removeObject(forKey: Identity.hotkeysAssignment)
        assignment = Hotkeys.stored(store)
        recording = nil
        refused = nil
        reconcile()
    }
}

/// Registration at macOS through Carbon
final class CarbonRegistration: HotkeyRegistration {
    var pressed: ((HotkeyCommand) -> Void)?
    private var registered: [HotkeyCommand: EventHotKeyRef] = [:]
    private var receiverStatus: OSStatus = noErr

    init() {
        var kind = EventTypeSpec(eventClass: OSType(kEventClassKeyboard),
                                 eventKind: UInt32(kEventHotKeyPressed))
        // The registration lives as long as the app, so the pointer stays valid
        let own = Unmanaged.passUnretained(self).toOpaque()
        receiverStatus = InstallEventHandler(GetApplicationEventTarget(), { _, event, pointer in
            var id = EventHotKeyID()
            let status = GetEventParameter(event, EventParamName(kEventParamDirectObject),
                                           EventParamType(typeEventHotKeyID), nil,
                                           MemoryLayout<EventHotKeyID>.size, nil, &id)
            guard status == noErr, let pointer, id.signature == Identity.hotkeysSignature,
                  HotkeyCommand.allCases.indices.contains(Int(id.id))
            else { return OSStatus(eventNotHandledErr) }
            let registration = Unmanaged<CarbonRegistration>.fromOpaque(pointer).takeUnretainedValue()
            registration.pressed?(HotkeyCommand.allCases[Int(id.id)])
            return noErr
        }, 1, &kind, own, nil)
    }

    func register(_ hotkey: Hotkey, for command: HotkeyCommand) -> OSStatus {
        // Without a receiver no key press would arrive, but the other programs would miss the shortcut
        guard receiverStatus == noErr else { return receiverStatus }
        unregister(command)
        let number = UInt32(HotkeyCommand.allCases.firstIndex(of: command)!)
        var handle: EventHotKeyRef?
        let status = RegisterEventHotKey(hotkey.key, hotkey.modifiers,
                                         EventHotKeyID(signature: Identity.hotkeysSignature,
                                                       id: number),
                                         GetApplicationEventTarget(),
                                         OptionBits(kEventHotKeyExclusive), &handle)
        if status == noErr { registered[command] = handle }
        return status
    }

    func unregister(_ command: HotkeyCommand) {
        if let handle = registered.removeValue(forKey: command) { UnregisterEventHotKey(handle) }
    }

    /// A shortcut of macOS is refused by the registration already (measured on Stimmwerk on
    /// 2026-12-30 with ⌃←), but with the same error as for a foreign program. Only the list says that
    /// it can be changed in the System Settings. If macOS does not answer, it is empty, and the
    /// general message stays
    func fromMacOS() -> [Hotkey] {
        var raw: Unmanaged<CFArray>?
        guard CopySymbolicHotKeys(&raw) == noErr,
              let list = raw?.takeRetainedValue() as? [[String: Any]] else { return [] }
        return list.compactMap { entry in
            guard entry[kHISymbolicHotKeyEnabled as String] as? Bool == true,
                  let key = entry[kHISymbolicHotKeyCode as String] as? Int,
                  let modifiers = entry[kHISymbolicHotKeyModifiers as String] as? Int,
                  let code = UInt32(exactly: key), let mask = UInt32(exactly: modifiers)
            else { return nil }
            // For arrow and function keys the flag of the fn key stands there as well
            return Hotkey(key: code, modifiers: mask & Hotkey.allModifiers)
        }
    }
}
