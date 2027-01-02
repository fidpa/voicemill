// Setup.swift - window "Set up voicemill" in five steps
//
// Check the Mac, load the models, listening test, register the conversation mode, done (plan,
// section 9). What is checked and written, the core in the bundle decides: models.py check and
// load, claude_speak.py set and register, each with --json. The window only shows.
import AppKit
import SwiftUI

final class SetupModel: ObservableObject {
    let core = Core.bundle
    /// After registering or keeping: the menu determines the core anew
    var done: (() -> Void)?

    @Published var step = 0

    // Check Mac
    @Published var placeGood = true
    @Published var freeGB = 0.0
    @Published var spaceGood = true
    @Published var claudePresent = true

    // Models
    @Published var modelsPresent: Bool?
    @Published var loading = false
    @Published var loaded = 0.0
    @Published var total = 0.0
    @Published var modelError = ""
    private var loadProcess: Process?

    // Listening test
    @Published var voice = Identity.defaultVoice
    @Published var sampleRunning = false
    @Published var sampleError = ""
    /// Voice not saved or overridden. A field of its own, because the next step already fetches
    /// the plan and empties message
    @Published var voiceNotice = ""
    var voices: [String] { core.voices }

    // Conversation mode
    @Published var alwaysOn = true
    @Published var announceWaiting = false
    /// Hook MessageDisplay (register --display): off, because it slows the terminal down
    @Published var display = false
    @Published var plan: [String] = []
    @Published var planSwitch: [String] = []
    @Published var conflict = false
    @Published var message = ""
    @Published var working = false
    @Published var keep = false
    /// The last plan came back without a check value; the window then offers "Try again"
    @Published private(set) var planMissing = false
    /// Check values for the plan shown. Empty they lock the buttons: with an empty value the core
    /// would write unchecked
    @Published private(set) var checkValue = ""
    @Published private(set) var checkValueSwitch = ""
    /// Requests for the plan, counted, and the latest whose answer applies
    private var planRequest = 0
    private var planState = 0

    func macCheck() {
        let path = Bundle.main.bundlePath
        placeGood = !path.contains("/AppTranslocation/") && !path.hasPrefix("/Volumes/")
        let values = try? FileManager.default.homeDirectoryForCurrentUser.resourceValues(
            forKeys: [.volumeAvailableCapacityForImportantUsageKey])
        let free = values?.volumeAvailableCapacityForImportantUsage ?? 0
        freeGB = Double(free) / 1e9
        claudePresent = FileManager.default.fileExists(atPath: Identity.claudeDir.path)
            || Identity.claudePlaces.contains { FileManager.default.isExecutableFile(atPath: $0) }
        Call.start(core.process(core.modelsScript, ["check", "--json"])) { run in
            self.modelsPresent = run.json["complete"] as? Bool ?? false
            self.spaceGood = self.modelsPresent == true || free >= Identity.spaceNeeded
        }
    }

    var macGood: Bool { placeGood && spaceGood && modelsPresent != nil }

    func modelsLoad() {
        loading = true
        modelError = ""
        let p = core.process(core.modelsScript, ["load", "--json"])
        loadProcess = p
        Call.lines(p, line: { event in
            switch event["event"] as? String {
            case "start", "progress":
                self.total = (event["total"] as? Double) ?? self.total
                self.loaded = (event["loaded"] as? Double) ?? 0
            case "error":
                self.modelError = event["message"] as? String ?? ""
            default:
                break
            }
        }, done: { run in
            self.loading = false
            self.loadProcess = nil
            if run.rc == 0 {
                self.modelsPresent = true
            } else if self.modelError.isEmpty && run.rc != 130 {
                self.modelError = run.message
            }
        })
    }

    /// Like Ctrl-C in the terminal: models.py ends with 130, the started file is discarded
    func loadCancel() { loadProcess?.interrupt() }

    func sample() {
        sampleRunning = true
        sampleError = ""
        let p = core.speak(["--wait", "-v", voice, "-t", Identity.sampleTempo,
                            "--louder", Identity.sampleLouder, Texts.sampleSentence])
        Call.start(p) { run in
            self.sampleRunning = false
            if run.rc != 0 { self.sampleError = run.message }
        }
    }

    func voiceSave() {
        let name = voice
        voiceNotice = ""
        Call.start(core.process(core.hookScript,
                                ["set", "SPEAK_VOICE=\(name)", "--json"])) { run in
            guard run.rc == 0 else {
                self.voiceNotice = Texts.voiceNotSaved(run.message)
                return
            }
            let sources = run.json["overridden"] as? [String] ?? []
            if !MenuBar.applied(run.json, chosen: name, previous: nil).takesEffect
                && !sources.isEmpty {
                self.voiceNotice = Texts.overriddenText(Texts.theVoice, sources)
            }
        }
    }

    private var options: [String] {
        (alwaysOn ? ["--always-on"] : []) + (announceWaiting ? ["--announce-waiting"] : [])
            + (display ? ["--display"] : [])
    }

    /// Fetch the plan without writing; with another installation also the plan with --switch,
    /// so that the user sees what that changes. afterError leaves the message of a failed
    /// registration standing. Answers can overtake each other: only one applies whose switches
    /// still stand the same and after which no later one came
    func planFetch(afterError: Bool = false) {
        if !afterError { message = "" }
        planMissing = false
        checkValue = ""
        checkValueSwitch = ""
        planRequest += 1
        let request = planRequest, input = options
        Call.start(core.process(core.hookScript, ["register"] + input + ["--json"])) { run in
            guard input == self.options, request > self.planState else { return }
            self.planState = request
            // An older answer to the same switches may already have reported an error
            if !afterError { self.message = "" }
            let json = run.json
            self.checkValue = json["check_value"] as? String ?? ""
            self.planMissing = self.checkValue.isEmpty
            self.plan = Self.lines(json)
            let conflicts = json["conflicts"] as? [String] ?? []
            self.conflict = conflicts.contains { $0.contains("other installation") }
            if !self.conflict && !conflicts.isEmpty {
                self.message = conflicts.joined(separator: "\n")
            } else if conflicts.isEmpty && run.rc != 0 {
                self.message = run.message
            }
            if self.conflict {
                let p = self.core.process(self.core.hookScript,
                                          ["register"] + input + ["--switch", "--json"])
                Call.start(p) { run in
                    guard input == self.options, request == self.planState else { return }
                    self.planSwitch = Self.lines(run.json)
                    // A check value comes with conflicts too, switching would still not work
                    if run.rc == 0, let value = run.json["check_value"] as? String, !value.isEmpty {
                        self.checkValueSwitch = value
                        return
                    }
                    self.planMissing = true
                    let conflicts = run.json["conflicts"] as? [String] ?? []
                    self.message = conflicts.isEmpty ? run.message : conflicts.joined(separator: "\n")
                }
            }
        }
    }

    private static func lines(_ json: [String: Any]) -> [String] {
        let steps = (json["steps"] as? [[String: Any]] ?? []).map {
            "\($0["event"] ?? ""): \($0["action"] ?? "")"
        }
        let link = (json["link"] as? [String: Any]).map { ["Command /speak: \($0["action"] ?? "")"] }
        return steps + (link ?? [])
    }

    func register(switching: Bool) {
        let value = switching ? checkValueSwitch : checkValue
        guard !working, !value.isEmpty else { return }
        working = true
        message = ""
        let arguments = ["register"] + options + (switching ? ["--switch"] : [])
            + ["--apply", value, "--json"]
        Call.start(core.process(core.hookScript, arguments)) { run in
            self.working = false
            let json = run.json
            if run.rc == 0 {
                self.keep = false
                self.step = 4
                self.done?()
            } else {
                let conflicts = json["conflicts"] as? [String] ?? []
                self.message = conflicts.isEmpty ? run.message : conflicts.joined(separator: "\n")
                self.planFetch(afterError: true)
            }
        }
    }

    func keepChoose() {
        keep = true
        step = 4
        done?()
    }
}

struct SetupView: View {
    @ObservedObject var model: SetupModel
    let close: () -> Void
    static let size = NSSize(width: 560, height: 500)

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack(spacing: 12) {
                ForEach(Texts.steps.indices, id: \.self) { i in
                    Text(Texts.steps[i])
                        .fontWeight(i == model.step ? .bold : .regular)
                        .foregroundColor(i == model.step ? .primary : .secondary)
                }
            }
            Divider()
            // With an open change or a second installation the content is higher than the window;
            // header and buttons below then stay in place
            ScrollView {
                Group {
                    switch model.step {
                    case 0: macCheck
                    case 1: models
                    case 2: listeningTest
                    case 3: conversationMode
                    default: done
                    }
                }
                .frame(maxWidth: .infinity, alignment: .topLeading)
            }
            .frame(maxHeight: .infinity)
            // Every step begins at the top
            .id(model.step)
            Divider()
            HStack {
                if model.step > 0 && model.step < 4 {
                    Button(Texts.back) { model.step -= 1 }
                }
                Spacer()
                if model.step == 4 {
                    Button(Texts.close, action: close).keyboardShortcut(.defaultAction)
                } else if model.step == 3 {
                    conversationModeButtons
                } else {
                    Button(Texts.next) { next() }
                        .keyboardShortcut(.defaultAction)
                        .disabled(!nextPossible)
                }
            }
        }
        .padding(20)
        .frame(width: Self.size.width, height: Self.size.height)
        .onAppear { model.macCheck() }
    }

    private var nextPossible: Bool {
        switch model.step {
        case 0: return model.macGood
        case 1: return model.modelsPresent == true
        default: return !model.sampleRunning
        }
    }

    private func next() {
        if model.step == 2 {
            model.voiceSave()
            model.planFetch()
        }
        model.step += 1
    }

    private func line(_ good: Bool, _ text: String) -> some View {
        HStack(alignment: .top) {
            Image(systemName: good ? "checkmark.circle" : "exclamationmark.triangle")
            Text(text).fixedSize(horizontal: false, vertical: true)
        }
    }

    private var macCheck: some View {
        VStack(alignment: .leading, spacing: 10) {
            line(model.placeGood, model.placeGood ? Texts.placeGood : Texts.placeWrong)
            line(model.spaceGood, model.spaceGood ? Texts.space(model.freeGB) : Texts.spaceTooLittle)
            line(model.claudePresent, model.claudePresent ? Texts.claudePresent : Texts.claudeMissing)
            if !model.claudePresent {
                Link(Texts.claudeGuide, destination: URL(string: Identity.claudeCodeGuide)!)
            }
            if !model.macGood && model.modelsPresent != nil {
                Button(Texts.retry) { model.macCheck() }
            }
        }
    }

    private var models: some View {
        VStack(alignment: .leading, spacing: 10) {
            if model.modelsPresent == true {
                line(true, Texts.modelsPresent)
            } else {
                Text(Texts.modelsMissing).fixedSize(horizontal: false, vertical: true)
                if model.loading {
                    ProgressView(value: model.loaded, total: max(model.total, 1))
                    Text(Texts.modelsProgress(model.loaded / 1e9, model.total / 1e9))
                        .foregroundColor(.secondary)
                    Text(Texts.modelsAbort).font(.footnote).foregroundColor(.secondary)
                    Button(Texts.cancel) { model.loadCancel() }
                } else {
                    Button(model.modelError.isEmpty ? Texts.modelsLoad : Texts.retry) {
                        model.modelsLoad()
                    }
                }
                if !model.modelError.isEmpty {
                    line(false, model.modelError)
                }
            }
        }
    }

    private var listeningTest: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(Texts.sampleText).fixedSize(horizontal: false, vertical: true)
            Picker(Texts.voice, selection: $model.voice) {
                ForEach(model.voices, id: \.self) { Text($0).tag($0) }
            }
            .frame(maxWidth: 260)
            HStack {
                Button(Texts.speakSample) { model.sample() }.disabled(model.sampleRunning)
                if model.sampleRunning { Text(Texts.sampleRunning).foregroundColor(.secondary) }
            }
            if !model.sampleError.isEmpty {
                line(false, model.sampleError)
            }
        }
    }

    private var conversationMode: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text(Texts.consent).fixedSize(horizontal: false, vertical: true)
            Toggle(Texts.alwaysOn, isOn: $model.alwaysOn)
                .onChange(of: model.alwaysOn) { model.planFetch() }
            Text(Texts.alwaysOnNotice).font(.footnote).foregroundColor(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            Toggle(Texts.announceWaiting, isOn: $model.announceWaiting)
                .onChange(of: model.announceWaiting) { model.planFetch() }
            Toggle(Texts.display, isOn: $model.display)
                .onChange(of: model.display) { model.planFetch() }
            Text(Texts.displayNotice).font(.footnote).foregroundColor(.secondary)
                .fixedSize(horizontal: false, vertical: true)
            DisclosureGroup(Texts.showChange) {
                VStack(alignment: .leading) {
                    ForEach(model.conflict ? model.planSwitch : model.plan, id: \.self) {
                        Text($0).font(.system(.footnote, design: .monospaced))
                    }
                }
            }
            if !model.voiceNotice.isEmpty {
                line(false, model.voiceNotice)
            }
            if !model.message.isEmpty {
                line(false, model.message)
                if model.planMissing {
                    Button(Texts.retry) { model.planFetch() }
                }
            }
            if model.conflict {
                Text(Texts.otherInstallation).fixedSize(horizontal: false, vertical: true)
            }
        }
    }

    /// In the footer, so that they can be seen with long content too
    @ViewBuilder private var conversationModeButtons: some View {
        if model.conflict {
            Button(Texts.keep) { model.keepChoose() }
            Button(Texts.switchToApp) { model.register(switching: true) }
                .disabled(model.working || model.checkValueSwitch.isEmpty)
        } else {
            Button(Texts.register) { model.register(switching: false) }
                .keyboardShortcut(.defaultAction)
                .disabled(model.working || model.checkValue.isEmpty)
        }
    }

    private var done: some View {
        VStack(alignment: .leading, spacing: 10) {
            if model.keep {
                Text(Texts.keepText).fixedSize(horizontal: false, vertical: true)
            } else {
                line(true, Texts.registered)
            }
            Text(model.alwaysOn ? Texts.doneAlwaysOn : Texts.doneSpeak)
                .fixedSize(horizontal: false, vertical: true)
        }
    }
}

/// The window for it; one per app, on the second call it comes to the front
final class SetupWindow {
    private var window: NSWindow?

    func show(done: @escaping () -> Void) {
        if let window {
            NSApp.activate(ignoringOtherApps: true)
            window.makeKeyAndOrderFront(nil)
            return
        }
        let model = SetupModel()
        model.done = done
        let window = NSWindow(contentRect: NSRect(origin: .zero, size: SetupView.size),
                              styleMask: [.titled, .closable], backing: .buffered, defer: false)
        window.title = Texts.windowTitle
        window.isReleasedWhenClosed = false
        window.contentViewController = NSHostingController(
            rootView: SetupView(model: model) { [weak self] in self?.close() })
        window.center()
        NotificationCenter.default.addObserver(forName: NSWindow.willCloseNotification,
                                               object: window, queue: .main) {
            [weak self, weak model] _ in
            // Weak, because the observer stays: otherwise every closed model would lie in memory
            // until the end of the app
            model?.loadCancel()
            self?.window = nil
        }
        self.window = window
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
    }

    private func close() { window?.close() }
}
