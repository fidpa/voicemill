// MenuBar.swift - symbol and menu in the menu bar
//
// Every entry calls a command of the core (plan, section 10). Which core, the hooks decide: if
// they point to a clone, sample, mute, stop, replay, voice and tempo go there, otherwise into
// the bundle. Set up and remove always concern the entries of the app.
import AppKit
import ServiceManagement

final class MenuBar: NSObject, NSMenuDelegate {
    private let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
    private let state = ServiceState()
    private let setup = SetupWindow()
    private var core = Core.bundle
    private var voice = Identity.defaultVoice
    /// SPEAK_TEMPO as it applies to the Stop hook; nil: not set, the default applies
    private var tempo: String?
    /// check reports the tempo that applies as invalid (area Identity.tempoArea)
    private var tempoInvalid = false
    /// Whether the tempo has been read; otherwise the menu Tempo sets no check mark instead of
    /// silently showing the default
    private var tempoKnown = false
    /// Counts the choices in the menu: a check that started before the last choice is outdated
    /// (with ssh in the device choice it takes a few seconds)
    private var reading = 0

    private let statusLine = NSMenuItem(title: Texts.serviceOff, action: nil, keyEquivalent: "")
    private lazy var muteEntry = entry(Texts.mute, #selector(muteToggle))
    private let voicesMenu = NSMenu()
    private let tempoMenu = NSMenu()
    private lazy var loginEntry = entry(Texts.startAtLogin, #selector(loginToggle))

    func start() {
        state.changed = { [weak self] in self?.symbolSet() }
        state.watch()
        symbolSet()
        item.menu = menuBuild()
        coreDetermine { hooks in
            // On the first start without registered hooks: set up right away
            if hooks.isEmpty && !UserDefaults.standard.bool(forKey: Identity.setupShown) {
                self.setUp()
            }
        }
    }

    private func entry(_ title: String, _ action: Selector, _ key: String = "") -> NSMenuItem {
        let e = NSMenuItem(title: title, action: action, keyEquivalent: key)
        e.target = self
        return e
    }

    private func menuBuild() -> NSMenu {
        let menu = NSMenu()
        menu.delegate = self
        statusLine.isEnabled = false
        menu.addItem(statusLine)
        menu.addItem(.separator())
        menu.addItem(muteEntry)
        menu.addItem(entry(Texts.stop, #selector(stop)))
        menu.addItem(entry(Texts.replay, #selector(replay)))
        let voices = NSMenuItem(title: Texts.voice, action: nil, keyEquivalent: "")
        voices.submenu = voicesMenu
        menu.addItem(voices)
        let tempos = NSMenuItem(title: Texts.tempo, action: nil, keyEquivalent: "")
        tempos.submenu = tempoMenu
        menu.addItem(tempos)
        menu.addItem(entry(Texts.speakSample, #selector(sample), "p"))
        menu.addItem(.separator())
        let mode = NSMenuItem(title: Texts.conversationMode, action: nil, keyEquivalent: "")
        let modeMenu = NSMenu()
        modeMenu.addItem(entry(Texts.setUp, #selector(setUp)))
        modeMenu.addItem(entry(Texts.check, #selector(check)))
        modeMenu.addItem(entry(Texts.remove, #selector(remove)))
        mode.submenu = modeMenu
        menu.addItem(mode)
        menu.addItem(entry(Texts.quitService, #selector(quitService)))
        menu.addItem(.separator())
        menu.addItem(loginEntry)
        menu.addItem(entry(Texts.openLog, #selector(openLog)))
        menu.addItem(entry(Texts.about, #selector(about)))
        menu.addItem(entry(Texts.updates, #selector(updates)))
        menu.addItem(.separator())
        menu.addItem(entry(Texts.quitApp, #selector(quit), "q"))
        return menu
    }

    private func symbolSet() {
        item.button?.image = Symbol.organPipes(state.phase, mute: state.mute)
    }

    // MARK: Menu opens

    func menuWillOpen(_ menu: NSMenu) {
        guard menu === item.menu else { return }
        state.read()
        muteEntry.state = state.mute ? .on : .off
        loginEntry.state = SMAppService.mainApp.status == .enabled ? .on : .off
        voicesMenu.removeAllItems()
        for name in core.voices {
            let e = entry(name, #selector(voiceChoose(_:)))
            e.state = name == voice ? .on : .off
            voicesMenu.addItem(e)
        }
        tempoMenuFill()
        ServiceState.status { [weak self] status in self?.statusLineSet(status) }
    }

    private static func equal(_ a: Double, _ b: Double) -> Bool { abs(a - b) < 0.001 }
    private static let defaultTempo = Double(Identity.sampleTempo) ?? 1.1

    /// Nine values from Identity.tempoValues; a value outside the list as an entry of its own
    /// below, not clickable (without an action NSMenu disables it)
    private func tempoMenuFill() {
        tempoMenu.removeAllItems()
        // nil: not set, so the default; set but not a number: no entry matches
        let effective: Double? = tempo.map { Double($0) } ?? MenuBar.defaultTempo
        var matched = false
        for text in Identity.tempoValues {
            let value = Double(text) ?? 0
            let isDefault = MenuBar.equal(value, MenuBar.defaultTempo)
            let e = entry(Texts.tempoEntry(value, isDefault: isDefault),
                          #selector(tempoChoose(_:)))
            e.representedObject = text
            let matches = effective.map { MenuBar.equal($0, value) } ?? false
            let checked = tempoKnown && !tempoInvalid && matches
            e.state = checked ? .on : .off
            matched = matched || checked
            tempoMenu.addItem(e)
        }
        if tempoKnown, let tempo, tempoInvalid || !matched {
            tempoMenu.addItem(.separator())
            let title = tempoInvalid ? Texts.tempoInvalid(tempo) : Texts.tempoByHand(tempo)
            let e = NSMenuItem(title: title, action: nil, keyEquivalent: "")
            e.state = tempoInvalid ? .off : .on
            tempoMenu.addItem(e)
        }
    }

    private func statusLineSet(_ status: [String: Any]?) {
        guard let status, status["ok"] as? Bool == true else {
            statusLine.title = Texts.serviceOff
            return
        }
        let phase: String
        switch (status["state"] as? String, status["speaking"] as? Bool) {
        case ("ready", true): phase = Texts.serviceSpeaking
        case ("ready", _): phase = Texts.serviceReady
        case ("loading", _): phase = Texts.serviceLoading
        default: phase = Texts.serviceError
        }
        let version = status["version"] as? String ?? ""
        let fromApp = (status["core"] as? String ?? "").contains(".app/Contents/Resources/")
        statusLine.title = [phase, version, fromApp ? Texts.fromTheApp : Texts.fromTheClone]
            .filter { !$0.isEmpty }.joined(separator: " · ")
    }

    /// Which core speaks: the one the hooks point to (check --json, hooks_core), else the
    /// bundle. Plus voice and tempo from the lines of check
    private func coreDetermine(done: @escaping ([String]) -> Void = { _ in }) {
        let bundle = Core.bundle
        let start = reading
        Call.start(bundle.process(bundle.hookScript, ["check", "--json"])) { run in
            let json = run.json
            let hooks = json["hooks_core"] as? [String] ?? []
            self.core = hooks.count == 1 ? (Core.forScript(hooks[0]) ?? bundle) : bundle
            // After a choice in the menu this result shows an old state
            if self.reading == start {
                self.settingsRead(json)
            }
            done(hooks)
        }
    }

    /// Voice and tempo from the lines under Variable; only lines of level ok, errors about the
    /// tempo are in the area Identity.tempoArea
    private func settingsRead(_ json: [String: Any]) {
        voice = Identity.defaultVoice
        tempo = nil
        tempoInvalid = false
        guard let lines = json["lines"] as? [[String: Any]] else {
            tempoKnown = false
            return
        }
        tempoKnown = true
        for line in lines {
            let text = line["text"] as? String ?? ""
            let area = line["area"] as? String
            let level = line["level"] as? String
            if area == Identity.tempoArea, level == "error" {
                tempoInvalid = true
            }
            guard area == "Variable", level == "ok" else { continue }
            if text.hasPrefix("SPEAK_VOICE=") {
                voice = String(text.dropFirst("SPEAK_VOICE=".count))
            } else if text.hasPrefix("SPEAK_TEMPO=") {
                tempo = String(text.dropFirst("SPEAK_TEMPO=".count))
            }
        }
    }

    /// Result of set --json: the value that applies to the Stop hook afterwards (nil: not set),
    /// and whether it is the chosen one. A core before v0.6.0 returns no effective; then the
    /// chosen value applies if nothing overrides, else the previous one stays
    private static func applied(_ json: [String: Any], chosen: String?,
                                previous: String?) -> (effective: String?, takesEffect: Bool) {
        let sources = json["overridden"] as? [String] ?? []
        let effective = json.keys.contains("effective") ? json["effective"] as? String
            : (sources.isEmpty ? chosen : previous)
        return (effective, effective == chosen)
    }

    // MARK: Entries

    private func hook(_ arguments: [String], done: ((Run) -> Void)? = nil) {
        Call.start(core.process(core.hookScript, arguments)) { run in
            if let done {
                done(run)
            } else if run.rc != 0 {
                self.report(Texts.errorTitle, run.message)
            }
        }
    }

    @objc private func muteToggle() { hook(["key-mute"]) }
    @objc private func stop() { hook(["key-stop"]) }
    @objc private func replay() { hook(["replay"]) }

    @objc private func voiceChoose(_ sender: NSMenuItem) {
        let name = sender.title
        reading += 1
        hook(["set", "SPEAK_VOICE=\(name)", "--json"]) { run in
            guard run.rc == 0 else { return self.report(Texts.errorTitle, run.message) }
            let json = run.json
            let (effective, takesEffect) = MenuBar.applied(json, chosen: name, previous: self.voice)
            self.voice = effective ?? Identity.defaultVoice
            let sources = json["overridden"] as? [String] ?? []
            if !takesEffect && !sources.isEmpty {
                self.report(Texts.overridden, Texts.overriddenText(Texts.theVoice, sources))
            }
        }
    }

    /// The default removes the line, so that the device follows a later change of the default.
    /// If the new tempo applies, the sample plays: whoever chooses a tempo wants to hear it
    @objc private func tempoChoose(_ sender: NSMenuItem) {
        guard let text = sender.representedObject as? String else { return }
        let isDefault = Double(text).map { MenuBar.equal($0, MenuBar.defaultTempo) } ?? false
        if isDefault && tempoKnown && tempo == nil { return }  // applies already
        let chosen: String? = isDefault ? nil : text
        reading += 1
        hook(["set", "SPEAK_TEMPO=\(chosen ?? "")", "--json"]) { run in
            guard run.rc == 0 else { return self.report(Texts.errorTitle, run.message) }
            let json = run.json
            let (effective, takesEffect) = MenuBar.applied(json, chosen: chosen, previous: self.tempo)
            self.tempo = effective
            if takesEffect {
                self.tempoKnown = true
                self.tempoInvalid = false
                self.sample()
                return
            }
            let sources = json["overridden"] as? [String] ?? []
            if !sources.isEmpty {
                self.report(Texts.overridden, chosen == nil
                    ? Texts.overriddenRemovedText(Texts.theTempo, sources)
                    : Texts.overriddenText(Texts.theTempo, sources))
            }
        }
    }

    /// Tempo of the sample: the one that applies, as long as it has been read and is valid
    private var sampleTempo: String {
        guard tempoKnown, !tempoInvalid, let tempo else { return Identity.sampleTempo }
        return tempo
    }

    @objc private func sample() {
        Call.start(core.speak(["-v", voice, "-t", sampleTempo,
                               "--louder", Identity.sampleLouder, Texts.sampleSentence])) { run in
            if run.rc != 0 { self.report(Texts.errorTitle, run.message) }
        }
    }

    @objc private func setUp() {
        UserDefaults.standard.set(true, forKey: Identity.setupShown)
        setup.show { [weak self] in self?.coreDetermine() }
    }

    @objc private func check() {
        hook(["check", "--json"]) { run in
            let json = run.json
            let lines = (json["lines"] as? [[String: Any]] ?? []).map { z -> String in
                let lead = ["error": "ERROR: ", "notice": "Notice: "][z["level"] as? String ?? ""]
                return "\(z["area"] ?? ""): \(lead ?? "")\(z["text"] ?? "")"
            }
            let problems = json["problems"] as? Int ?? 0
            self.report(Texts.checkTitle,
                        ([problems == 0 ? Texts.checkAllPresent : Texts.checkProblems(problems)]
                         + lines).joined(separator: "\n"))
        }
    }

    @objc private func remove() {
        let bundle = Core.bundle
        Call.start(bundle.process(bundle.hookScript, ["unregister", "--json"])) { run in
            let json = run.json
            guard json["change"] as? Bool == true else {
                return self.report(Texts.removeTitle,
                                   json.isEmpty ? run.message : Texts.removeNothing)
            }
            let alert = NSAlert()
            alert.messageText = Texts.removeTitle
            alert.informativeText = Texts.removeText
            alert.addButton(withTitle: Texts.remove.replacingOccurrences(of: " …", with: ""))
            alert.addButton(withTitle: Texts.cancel)
            NSApp.activate(ignoringOtherApps: true)
            guard alert.runModal() == .alertFirstButtonReturn else { return }
            let checkValue = json["check_value"] as? String ?? ""
            Call.start(bundle.process(bundle.hookScript,
                                      ["unregister", "--apply", checkValue, "--json"])) { run in
                self.report(run.rc == 0 ? Texts.removed : Texts.errorTitle,
                            run.rc == 0 ? "" : run.message)
                self.coreDetermine()
            }
        }
    }

    @objc private func quitService() {
        Call.start(core.speak(["--quit"])) { _ in self.state.read() }
    }

    @objc private func loginToggle() {
        do {
            if SMAppService.mainApp.status == .enabled {
                try SMAppService.mainApp.unregister()
            } else {
                try SMAppService.mainApp.register()
            }
        } catch {
            report(Texts.errorTitle, error.localizedDescription)
        }
    }

    @objc private func openLog() {
        let file = Identity.log
        let target = FileManager.default.fileExists(atPath: file.path)
            ? file : file.deletingLastPathComponent()
        NSWorkspace.shared.open(target)
    }

    private var version: String {
        Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? ""
    }

    @objc private func about() {
        let alert = NSAlert()
        alert.messageText = "voicemill \(version)"
        alert.informativeText = Texts.aboutText
        alert.addButton(withTitle: Texts.ok)
        alert.addButton(withTitle: Texts.sourceCode)
        NSApp.activate(ignoringOtherApps: true)
        if alert.runModal() == .alertSecondButtonReturn {
            NSWorkspace.shared.open(URL(string: "\(Identity.repo)/releases/tag/v\(version)")!)
        }
    }

    /// On click once the GitHub API; otherwise the app calls nothing on the network
    @objc private func updates() {
        var request = URLRequest(url: URL(string: Identity.latestRelease)!)
        request.setValue("application/vnd.github+json", forHTTPHeaderField: "Accept")
        request.timeoutInterval = 15
        URLSession.shared.dataTask(with: request) { data, _, _ in
            let json = data.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
            DispatchQueue.main.async { self.updateReport(json) }
        }.resume()
    }

    private func updateReport(_ json: [String: Any]?) {
        guard let tag = json?["tag_name"] as? String, let page = json?["html_url"] as? String else {
            return report(Texts.errorTitle, Texts.updatesError)
        }
        let new = String(tag.dropFirst(tag.hasPrefix("v") ? 1 : 0))
        guard new.compare(version, options: .numeric) == .orderedDescending else {
            return report(Texts.upToDate, "")
        }
        let brew = FileManager.default.fileExists(atPath: Identity.caskDir)
        let alert = NSAlert()
        alert.messageText = Texts.newer(new)
        alert.informativeText = brew ? "\(Texts.newerBrew)\n\(Identity.brewUpgrade)" : Texts.newerDownload
        alert.addButton(withTitle: Texts.ok)
        alert.addButton(withTitle: Texts.toRelease)
        NSApp.activate(ignoringOtherApps: true)
        if alert.runModal() == .alertSecondButtonReturn {
            NSWorkspace.shared.open(URL(string: page)!)
        }
    }

    @objc private func quit() { NSApp.terminate(nil) }

    private func report(_ title: String, _ text: String) {
        let alert = NSAlert()
        alert.messageText = title
        alert.informativeText = text
        alert.addButton(withTitle: Texts.ok)
        NSApp.activate(ignoringOtherApps: true)
        alert.runModal()
    }
}
