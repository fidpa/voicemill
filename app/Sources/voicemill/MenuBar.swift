// MenuBar.swift - symbol and menu in the menu bar
//
// Every entry calls a command of the core (plan, section 10). Which core, the hooks decide: if
// they point to a clone, sample, mute, stop, replay and voice go there, otherwise into the
// bundle. Set up and remove always concern the entries of the app.
import AppKit
import ServiceManagement

final class MenuBar: NSObject, NSMenuDelegate {
    private let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
    private let state = ServiceState()
    private let setup = SetupWindow()
    private var core = Core.bundle
    private var voice = Identity.defaultVoice

    private let statusLine = NSMenuItem(title: Texts.serviceOff, action: nil, keyEquivalent: "")
    private lazy var muteEntry = entry(Texts.mute, #selector(muteToggle))
    private let voicesMenu = NSMenu()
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
        ServiceState.status { [weak self] status in self?.statusLineSet(status) }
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
    /// bundle. Plus the configured voice from the lines of check
    private func coreDetermine(done: @escaping ([String]) -> Void = { _ in }) {
        let bundle = Core.bundle
        Call.start(bundle.process(bundle.hookScript, ["check", "--json"])) { run in
            let json = run.json
            let hooks = json["hooks_core"] as? [String] ?? []
            self.core = hooks.count == 1 ? (Core.forScript(hooks[0]) ?? bundle) : bundle
            self.voice = Identity.defaultVoice
            for line in json["lines"] as? [[String: Any]] ?? [] {
                let text = line["text"] as? String ?? ""
                if line["area"] as? String == "Variable", text.hasPrefix("SPEAK_VOICE=") {
                    self.voice = String(text.dropFirst("SPEAK_VOICE=".count))
                }
            }
            done(hooks)
        }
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
        hook(["set", "SPEAK_VOICE=\(name)", "--json"]) { run in
            guard run.rc == 0 else { return self.report(Texts.errorTitle, run.message) }
            self.voice = name
            let sources = run.json["overridden"] as? [String] ?? []
            if !sources.isEmpty {
                self.report(Texts.overridden, Texts.overriddenText(sources))
            }
        }
    }

    @objc private func sample() {
        Call.start(core.speak(["-v", voice, "-t", Identity.sampleTempo,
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
