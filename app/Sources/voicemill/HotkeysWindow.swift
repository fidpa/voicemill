// HotkeysWindow.swift - window "Keyboard shortcuts": switch and recording of the four shortcuts
//
// Only shows and passes keys on; Hotkeys.swift decides what works and what applies.
import AppKit
import Carbon.HIToolbox
import SwiftUI

struct HotkeysView: View {
    @ObservedObject var model: Hotkeys

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Toggle(Texts.hotkeysTurnOn,
                   isOn: Binding(get: { model.on }, set: { model.turn($0) }))
            ForEach(HotkeyCommand.allCases, id: \.self) { row($0) }
            Text(model.recording == nil ? Texts.hotkeysNotice : Texts.hotkeyRecordingNotice)
                .font(.footnote).foregroundColor(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            Button(Texts.hotkeysSuggestions) { model.suggestionsRestore() }
        }
        .padding(20)
        .frame(width: 440, alignment: .leading)
    }

    private func row(_ command: HotkeyCommand) -> some View {
        let isRecording = model.recording == command
        let hotkey = model.assignment[command]?.display
        let reason = isRecording ? model.refused : model.errors[command]
        return VStack(alignment: .leading, spacing: 4) {
            HStack {
                Text(command.title).frame(width: 130, alignment: .leading)
                Button {
                    if isRecording { model.recordingEnd() } else { model.record(command) }
                } label: {
                    Text(isRecording ? Texts.hotkeyPress : hotkey ?? Texts.hotkeyNone)
                        .foregroundColor(isRecording || hotkey == nil ? .secondary : .primary)
                        .frame(width: 160)
                }
                .accessibilityLabel(Texts.hotkeyChange(command.title))
                .accessibilityValue(isRecording ? Texts.hotkeyPress
                    : hotkey ?? Texts.hotkeyNone)
                Button { model.clear(command) } label: { Image(systemName: "xmark.circle.fill") }
                    .buttonStyle(.plain)
                    .foregroundColor(.secondary)
                    .disabled(hotkey == nil)
                    .accessibilityLabel(Texts.hotkeyClear(command.title))
            }
            if let reason {
                HStack(alignment: .top) {
                    Image(systemName: "exclamationmark.triangle")
                    Text(reason.text).fixedSize(horizontal: false, vertical: true)
                }
                .font(.footnote)
            }
        }
    }
}

/// The window for it; one per app, on the second call it comes to the front
final class HotkeysWindow {
    private let model: Hotkeys
    private var window: NSWindow?
    private var keys: Any?

    init(_ model: Hotkeys) { self.model = model }

    func show() {
        model.reconcile()
        if window == nil { build() }
        NSApp.activate(ignoringOtherApps: true)
        window?.makeKeyAndOrderFront(nil)
    }

    private func build() {
        let window = NSWindow(
            contentViewController: NSHostingController(rootView: HotkeysView(model: model)))
        window.styleMask = [.titled, .closable]
        window.title = Texts.hotkeysTitle
        window.isReleasedWhenClosed = false
        window.center()
        // If the user switches away, the recording ends: as long as it runs, no shortcut applies
        NotificationCenter.default.addObserver(forName: NSWindow.didResignKeyNotification,
                                               object: window, queue: .main) { [weak self] _ in
            self?.model.recordingEnd()
        }
        keys = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { [weak self] event in
            guard let self, self.model.recording != nil, event.window === self.window
            else { return event }
            if !event.isARepeat { self.model.press(Hotkey(event)) }
            return nil
        }
        self.window = window
    }
}

extension Hotkey {
    init(_ event: NSEvent) {
        let pairs: [(NSEvent.ModifierFlags, Int)] = [
            (.control, controlKey), (.option, optionKey), (.shift, shiftKey), (.command, cmdKey),
        ]
        self.init(key: UInt32(event.keyCode),
                  modifiers: pairs.filter { event.modifierFlags.contains($0.0) }
                      .reduce(0) { $0 | UInt32($1.1) })
    }
}
