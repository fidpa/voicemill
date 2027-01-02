// MenuBar.swift - symbol and menu in the menu bar
//
// Every entry calls a command of the core (plan, section 10). Which core, the hooks decide: if
// they point to a clone, sample, mute, stop, replay, history, voice, tempo and the switches
// (let answers finish, microphone, speech marker) go there, otherwise into the bundle. Set up and
// remove always concern the entries of the app.
import AppKit
import ServiceManagement

final class MenuBar: NSObject, NSMenuDelegate {
    private let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
    private let state = ServiceState()
    private let setup = SetupWindow()
    private var core = Core.bundle
    /// Last answer of check; nil until the first one
    private var hookState: HookState?
    /// Whether a check that menuWillOpen started is running right now
    private var hookStateReading = false
    /// The user has opened the running app once more
    private var opened = false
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
    /// State and origin of the core from the last status of the service, for "About"
    private var coreState = ""

    private let statusLine = NSMenuItem(title: Texts.serviceOff, action: nil, keyEquivalent: "")
    private let volumeSlider = NSSlider(value: 100, minValue: 0, maxValue: 100,
                                        target: nil, action: nil)
    /// At most one call of volume runs; what comes in the meantime while dragging waits as the
    /// last value. So the core writes the values in the order of the slider
    private var volumeRunning = false
    private var volumePending: Int?
    private lazy var muteEntry = entry(Texts.mute, #selector(muteToggle), Identity.symbolMute)
    /// Fixed list, built once: menuWillOpen never changes it
    private let muteForMenu = NSMenu()
    private lazy var letFinishEntry = entry(Texts.letFinish, #selector(letFinishToggle),
                                            Identity.symbolLetFinish)
    private lazy var microphoneEntry = entry(Texts.microphone, #selector(microphoneToggle),
                                             Identity.symbolMicrophone)
    private lazy var headphonesEntry = entry(Texts.headphones, #selector(headphonesToggle),
                                             Identity.symbolHeadphones)
    /// Visible only while the switch is on and the output device does not report itself as
    /// headphones
    private lazy var headphonesDeviceEntry = entry(Texts.headphonesDevice(""),
                                                   #selector(headphonesDeviceToggle))
    private lazy var markerEntry = entry(Texts.marker, #selector(markerToggle),
                                         Identity.symbolMarker)
    private lazy var stockEntry = entry(Texts.stockOn, #selector(stockToggle),
                                        Identity.symbolStock)
    /// Lower other sounds: switch, slider of the level (visible only when on) and the ducker,
    /// which starts the watch and holds the tap (Ducker.swift)
    private let ducker = Ducker()
    private lazy var duckEntry = entry(Texts.duck, #selector(duckToggle), Identity.symbolDuck)
    private let duckLevelSlider = NSSlider(value: Double(Identity.duckLevelDefault), minValue: 0,
                                           maxValue: 100, target: nil, action: nil)
    private var duckLevelRow: NSMenuItem?
    private var duckLevelRunning = false
    private var duckLevelPending: Int?
    /// Visible only while SoundSource runs and the watch reports that the shortcuts are missing
    private lazy var shortcutsEntry = entry(Texts.shortcutsSetUp, #selector(shortcutsSetUp),
                                            Identity.symbolSetUp)
    private var shortcutsRunning = false
    /// Visible only while the service reports Core Audio as hanging (CoreAudio.swift)
    private lazy var coreAudioEntry = entry(Texts.coreAudioRestart, #selector(coreAudioRestart),
                                            Identity.symbolCoreAudio)
    private var coreAudioRunning = false
    private let notification = CoreAudioNotification()
    /// Service "Read aloud with voicemill" (ReadSelection.swift)
    private let selectionNotice = SelectionNotice()
    private(set) lazy var selectionReader = SelectionReader(notice: { [weak self] in
        self?.selectionNotice.show($0)
    }, setUp: { [weak self] in self?.setUp() })
    private lazy var notificationEntry = entry(Texts.coreAudioNotify,
                                               #selector(notificationToggle),
                                               Identity.symbolCoreAudioNotify)
    private let voicesMenu = NSMenu()
    private let tempoMenu = NSMenu()
    /// Entries whose title shows the value that applies ("Voice: coworker")
    private let voicesEntry = NSMenuItem(title: Texts.voice, action: nil, keyEquivalent: "")
    private let tempoEntry = NSMenuItem(title: Texts.tempo, action: nil, keyEquivalent: "")
    /// Visible only when the menu opens with the Option key held, as with Wi-Fi and Sound
    private lazy var quitServiceEntry = entry(Texts.quitService, #selector(quitService),
                                              Identity.symbolQuitService)
    private lazy var logEntry = entry(Texts.openLog, #selector(openLog), Identity.symbolLog)
    /// "Pause" or "Resume", depending on the state file of the service
    private lazy var pauseEntry = entry(Texts.pause, #selector(pauseToggle),
                                        Identity.symbolPause)
    /// Play missed answers; the title names the count from missed --json
    private lazy var missedEntry = entry(Texts.missed(nil), #selector(missed),
                                         Identity.symbolMissed)
    /// Whether a run of missed is playing right now, also one from a point in the history
    private var missedActive = false
    private let historyMenu = NSMenu()
    /// History read last (history --json): the menu shows it right away and rebuilds the
    /// submenu only when something changed; otherwise the entries would jump under the mouse
    /// pointer. nil: not read yet
    private var history: [[String: Any]]?
    private var historyMore = 0
    /// Reason why the history was not readable; nil if the last reading worked
    private var historyError: String?
    private var historyReading = false
    /// Projects muted for a while (projects --json): list read last, as with the history; the
    /// submenu rebuilds only on a change
    private let projectsMenu = NSMenu()
    private let projectsEntry = NSMenuItem(title: Texts.projects, action: nil, keyEquivalent: "")
    private var projects: [[String: Any]]?
    private var projectsMore = 0
    private var projectsError: String?
    private var projectsReading = false
    /// End of solo from projects --json; nil without solo or with a core without solo
    private var projectsSoloUntil: Date?
    /// Project of the answer that is playing, from the status of the service; empty if none
    private var speakingProject = ""
    /// System-wide keyboard shortcuts (Hotkeys.swift) and their window
    private let hotkeys = Hotkeys(store: .standard, registration: CarbonRegistration())
    private lazy var hotkeysWindow = HotkeysWindow(hotkeys)
    private lazy var hotkeysEntry = entry(Texts.hotkeys(withoutEffect: 0),
                                          #selector(hotkeysShow),
                                          Identity.symbolHotkeys)
    /// Reports that are open or about to open
    private var openReports: Set<String> = []
    private lazy var loginEntry = entry(Texts.startAtLogin, #selector(loginToggle),
                                        Identity.symbolLogin)

    func start() {
        state.changed = { [weak self] in
            self?.symbolSet()
            self?.coreAudioShow()
        }
        notification.changed = { [weak self] in self?.coreAudioShow() }
        state.watch()
        symbolSet()
        item.menu = menuBuild()
        rightClickWatch()
        hotkeys.start { [weak self] in self?.hotkeyPressed($0) }
        ducker.changed = { [weak self] in self?.duckShow() }
        ducker.reconcile()
        coreDetermine { self.setupOffer() }
    }

    /// Makes up for the setup that stayed closed when an action started the app. Asks anew before
    /// that, the hooks may be registered by now
    func openedAgain() {
        opened = true
        guard !UserDefaults.standard.bool(forKey: Identity.setupShown) else { return }
        coreDetermine { self.setupOffer() }
    }

    private func setupOffer() {
        let shown = UserDefaults.standard.bool(forKey: Identity.setupShown)
        if hookState?.setupDue(shown: shown,
                               actionCalled: SelectionState.shared.actionCalled,
                               opened: opened) == true {
            setUp()
        }
    }

    /// Right-click or ⌃-click on the symbol stops instead of opening the menu. With item.menu macOS
    /// opens it on every click; the monitor takes the click out before that, and the left click
    /// stays as it is. Under macOS 27.3.1 the ⌃-click arrives as rightMouseDown too (measured on
    /// Stimmwerk on 2026-12-30); the query of the key is for older systems
    private func rightClickWatch() {
        NSEvent.addLocalMonitorForEvents(matching: [.rightMouseDown, .leftMouseDown]) {
            [weak self] event in
            let right = event.type == .rightMouseDown || event.modifierFlags.contains(.control)
            guard let self, right, let window = self.item.button?.window,
                  event.window === window else { return event }
            Quitting.used = true
            self.stop()
            return nil
        }
    }

    private func entry(_ title: String, _ action: Selector, _ symbol: String? = nil,
                       _ key: String = "") -> NSMenuItem {
        let e = NSMenuItem(title: title, action: action, keyEquivalent: key)
        e.target = self
        if let symbol { MenuBar.symbol(e, symbol) }
        return e
    }

    /// Entry with a submenu
    private func submenu(_ e: NSMenuItem, _ menu: NSMenu, _ symbol: String) -> NSMenuItem {
        e.submenu = menu
        MenuBar.symbol(e, symbol)
        return e
    }

    /// SF Symbol at the entry. macOS 27 hides symbols in menus unless the entry asks for them
    /// with preferredImageVisibility .visible (1). Via KVC, because the CI on macos-15 builds
    /// with an SDK that does not know the property; older systems show the symbol anyway
    private static func symbol(_ e: NSMenuItem, _ name: String) {
        e.image = NSImage(systemSymbolName: name, accessibilityDescription: nil)
        if e.responds(to: NSSelectorFromString("setPreferredImageVisibility:")) {
            e.setValue(1, forKey: "preferredImageVisibility")
        }
    }

    /// Groups from top to bottom: volume and mute, playback, sound, switches and setup that one
    /// sets once, app. In the main menu and in the submenu
    /// Conversation mode every entry carries a symbol; mixed it looked restless. The lists in
    /// Mute for, Voice, Tempo and History stay without
    private func menuBuild() -> NSMenu {
        let menu = NSMenu()
        menu.delegate = self
        statusLine.isEnabled = false
        MenuBar.symbol(statusLine, Identity.symbolStatus)
        menu.addItem(statusLine)
        coreAudioEntry.isHidden = true
        menu.addItem(coreAudioEntry)
        menu.addItem(.separator())
        menu.addItem(volumeEntry())
        menu.addItem(muteEntry)
        // An entry with a submenu is not a reliable switch, therefore next to "Mute"
        for minutes in Identity.muteMinutes {
            let e = entry(Texts.muteDuration(minutes), #selector(muteFor(_:)))
            e.representedObject = minutes
            muteForMenu.addItem(e)
        }
        menu.addItem(submenu(NSMenuItem(title: Texts.muteFor, action: nil, keyEquivalent: ""),
                             muteForMenu, Identity.symbolMuteFor))
        menu.addItem(submenu(projectsEntry, projectsMenu, Identity.symbolProjects))
        projectsFill()
        menu.addItem(.separator())
        menu.addItem(pauseEntry)
        let stopEntry = entry(Texts.stop, #selector(stop), Identity.symbolStop)
        stopEntry.toolTip = Texts.stopHelp
        menu.addItem(stopEntry)
        menu.addItem(entry(Texts.replay, #selector(replay), Identity.symbolReplay))
        menu.addItem(missedEntry)
        menu.addItem(submenu(NSMenuItem(title: Texts.history, action: nil, keyEquivalent: ""),
                             historyMenu, Identity.symbolHistory))
        historyFill()
        menu.addItem(.separator())
        menu.addItem(submenu(voicesEntry, voicesMenu, Identity.symbolVoice))
        menu.addItem(submenu(tempoEntry, tempoMenu, Identity.symbolTempo))
        menu.addItem(entry(Texts.speakSample, #selector(sample), Identity.symbolSample, "p"))
        menu.addItem(.separator())
        letFinishEntry.toolTip = Texts.letFinishHelp
        menu.addItem(letFinishEntry)
        menu.addItem(microphoneEntry)
        headphonesEntry.toolTip = Texts.headphonesHelp
        menu.addItem(headphonesEntry)
        headphonesDeviceEntry.toolTip = Texts.headphonesDeviceHelp
        headphonesDeviceEntry.isHidden = true
        menu.addItem(headphonesDeviceEntry)
        menu.addItem(duckEntry)
        let row = duckLevelEntry()
        duckLevelRow = row
        menu.addItem(row)
        menu.addItem(shortcutsEntry)
        menu.addItem(.separator())
        let modeMenu = NSMenu()
        markerEntry.toolTip = Texts.markerHelp
        modeMenu.addItem(markerEntry)
        let stockMenu = NSMenu()
        stockEntry.toolTip = Texts.stockHelp
        stockMenu.addItem(stockEntry)
        stockMenu.addItem(entry(Texts.stockLast, #selector(stockRedoLast),
                                Identity.symbolStockLast))
        stockMenu.addItem(entry(Texts.stockAll, #selector(stockRedoAll),
                                Identity.symbolStockAll))
        modeMenu.addItem(submenu(NSMenuItem(title: Texts.stock, action: nil,
                                            keyEquivalent: ""),
                                 stockMenu, Identity.symbolStock))
        modeMenu.addItem(entry(Texts.setUp, #selector(setUp), Identity.symbolSetUp))
        modeMenu.addItem(entry(Texts.check, #selector(check), Identity.symbolCheck))
        modeMenu.addItem(entry(Texts.remove, #selector(remove), Identity.symbolRemove))
        menu.addItem(submenu(NSMenuItem(title: Texts.conversationMode, action: nil,
                                        keyEquivalent: ""),
                             modeMenu, Identity.symbolConversationMode))
        menu.addItem(hotkeysEntry)
        menu.addItem(notificationEntry)
        menu.addItem(quitServiceEntry)
        menu.addItem(loginEntry)
        menu.addItem(logEntry)
        menu.addItem(.separator())
        menu.addItem(entry(Texts.about, #selector(about), Identity.symbolAbout))
        menu.addItem(entry(Texts.updates, #selector(updates), Identity.symbolUpdates))
        menu.addItem(.separator())
        menu.addItem(entry(Texts.quitApp, #selector(quit), Identity.symbolQuit, "q"))
        return menu
    }

    /// Entry with its own view as in the Sound menu of macOS: speaker quiet, slider, speaker
    /// loud. The symbols are decoration, VoiceOver reads only the slider
    private func volumeEntry() -> NSMenuItem {
        volumeSlider.target = self
        volumeSlider.action = #selector(volumeChosen(_:))
        volumeSlider.isContinuous = true
        volumeSlider.setAccessibilityLabel(Texts.volume)
        volumeSlider.toolTip = Texts.volume
        volumeSlider.setContentHuggingPriority(.defaultLow, for: .horizontal)
        volumeSlider.widthAnchor.constraint(greaterThanOrEqualToConstant: 140).isActive = true
        func image(_ name: String) -> NSImageView {
            let view = NSImageView()
            view.image = NSImage(systemSymbolName: name, accessibilityDescription: nil)
            view.contentTintColor = .secondaryLabelColor
            view.setAccessibilityElement(false)
            view.setContentHuggingPriority(.required, for: .horizontal)
            return view
        }
        let row = NSStackView(views: [image(Identity.symbolQuiet), volumeSlider,
                                      image(Identity.symbolLoud)])
        row.orientation = .horizontal
        row.spacing = 6
        row.edgeInsets = NSEdgeInsets(top: 2, left: 14, bottom: 2, right: 14)
        row.frame = NSRect(x: 0, y: 0, width: 240, height: 26)
        row.autoresizingMask = [.width]
        let e = NSMenuItem()
        e.view = row
        return e
    }

    /// Slider of the level under "Lower other sounds": the name on the left, so that it differs
    /// from the slider of the volume. 0 means silent, 100 unchanged
    private func duckLevelEntry() -> NSMenuItem {
        duckLevelSlider.target = self
        duckLevelSlider.action = #selector(duckLevelChosen(_:))
        duckLevelSlider.isContinuous = true
        duckLevelSlider.setAccessibilityLabel(Texts.duckLevelHelp)
        duckLevelSlider.toolTip = Texts.duckLevelHelp
        duckLevelSlider.setContentHuggingPriority(.defaultLow, for: .horizontal)
        duckLevelSlider.widthAnchor.constraint(greaterThanOrEqualToConstant: 110).isActive = true
        let name = NSTextField(labelWithString: Texts.duckLevel)
        name.textColor = .secondaryLabelColor
        name.font = .menuFont(ofSize: 0)
        name.setAccessibilityElement(false)
        name.setContentHuggingPriority(.required, for: .horizontal)
        let row = NSStackView(views: [name, duckLevelSlider])
        row.orientation = .horizontal
        row.spacing = 8
        row.edgeInsets = NSEdgeInsets(top: 2, left: 38, bottom: 2, right: 14)
        row.frame = NSRect(x: 0, y: 0, width: 240, height: 26)
        row.autoresizingMask = [.width]
        let e = NSMenuItem()
        e.view = row
        return e
    }

    /// Check mark, slider and notice of the ducking from the files and the state of the ducker
    private func duckShow() {
        let on = ServiceState.duckOn()
        duckEntry.state = on ? .on : .off
        let soundsource = on && ducker.soundsource
        if on && ducker.disturbed {
            duckEntry.title = Texts.duckDisturbed
            duckEntry.toolTip = Texts.duckDisturbedHelp
        } else if soundsource && ducker.shortcuts == true {
            duckEntry.title = Texts.duck
            duckEntry.toolTip = Texts.duckViaSoundSourceHelp
        } else if soundsource && ducker.shortcuts == false {
            duckEntry.title = Texts.duckShortcutsMissing
            duckEntry.toolTip = Texts.duckShortcutsMissingHelp
        } else if soundsource {
            // An older core does not report the shortcuts and does not duck with SoundSource
            duckEntry.title = Texts.duckSoundSource
            duckEntry.toolTip = Texts.duckSoundSourceHelp
        } else {
            duckEntry.title = Texts.duck
            duckEntry.toolTip = nil
        }
        shortcutsEntry.isHidden = !(soundsource && ducker.shortcuts == false)
            && !shortcutsRunning
        shortcutsEntry.title = shortcutsRunning ? Texts.shortcutsRunning
            : Texts.shortcutsSetUp
        shortcutsEntry.isEnabled = !shortcutsRunning
        duckLevelRow?.isHidden = !on
        if !duckLevelRunning {
            duckLevelSlider.integerValue = ServiceState.duckLevelRead()
        }
    }

    /// Entry for the restart and switch of the notification; reports the hang if it is on
    private func coreAudioShow() {
        coreAudioEntry.isHidden = state.coreAudioHung != true
        coreAudioEntry.isEnabled = !coreAudioRunning
        coreAudioEntry.action = coreAudioRunning ? nil : #selector(coreAudioRestart)
        let blocked = notification.on && notification.denied
        notificationEntry.state = notification.on && !blocked ? .on : .off
        notificationEntry.title = blocked ? Texts.coreAudioNotifyOff : Texts.coreAudioNotify
        notificationEntry.toolTip = blocked ? Texts.coreAudioNotifyDenied
            : Texts.coreAudioNotifyHelp
        notification.reconcile(state.coreAudioHung)
    }

    /// For the end of the app: stop the watch and dissolve the tap
    func beforeEnd() {
        ducker.stopBeforeEnd()
    }

    private func symbolSet() {
        item.button?.image = Symbol.organPipes(state.phase, mute: state.mute,
                                               noHeadphones: state.headphonesMissing,
                                               failing: state.failing,
                                               solo: state.soloUntil != nil)
    }

    // MARK: Menu opens

    func menuWillOpen(_ menu: NSMenu) {
        guard menu === item.menu else { return }
        Quitting.used = true
        state.read()
        if !volumeRunning {
            volumeSlider.integerValue = ServiceState.volumeRead()
        }
        pauseEntry.title = state.paused ? Texts.resume : Texts.pause
        pauseEntry.toolTip = state.paused ? nil : Texts.pauseHelp
        MenuBar.symbol(pauseEntry, state.paused ? Identity.symbolResume : Identity.symbolPause)
        muteEntry.state = state.mute ? .on : .off
        muteEntry.title = state.muteUntil.map(Texts.muteUntil) ?? Texts.mute
        letFinishEntry.state = ServiceState.letFinishOn() ? .on : .off
        microphoneEntry.state = ServiceState.microphoneOn() ? .on : .off
        headphonesEntry.state = ServiceState.headphonesOnlyOn() ? .on : .off
        headphonesRead()
        markerEntry.state = ServiceState.markerOn() ? .on : .off
        stockEntry.state = ServiceState.stockOn() ? .on : .off
        // The switch may also have changed in the terminal
        ducker.reconcile()
        duckShow()
        coreAudioShow()
        notification.permissionRead()
        loginEntry.state = SMAppService.mainApp.status == .enabled ? .on : .off
        // What was taken last time may be free by now
        if !hotkeys.errors.isEmpty { hotkeys.reconcile() }
        hotkeysEntry.title = Texts.hotkeys(withoutEffect: hotkeys.errors.count)
        let option = NSEvent.modifierFlags.contains(.option)
        quitServiceEntry.isHidden = !option
        logEntry.isHidden = !option
        valuesInTitle()
        voicesMenu.removeAllItems()
        for name in core.voices {
            let e = entry(name, #selector(voiceChoose(_:)))
            e.state = name == voice ? .on : .off
            voicesMenu.addItem(e)
        }
        tempoMenuFill()
        // First rebuild with the last state, so that "4 min. ago" is right, then read anew
        projectsFill()
        projectsRead()
        historyRead()
        missedRead()
        let notice = selectionNotice.fetch()
        statusRead(notice)
        // The file may have been corrected by now
        if hookState?.reason != nil && !hookStateReading {
            hookStateReading = true
            coreDetermine {
                self.hookStateReading = false
                if self.hookState?.reason == nil { self.statusRead(notice) }
            }
        }
    }

    /// Status line from the status of the service; notice comes first once
    private func statusRead(_ notice: String?) {
        ServiceState.status { [weak self] status in
            self?.statusLineSet(status)
            if let notice { self?.statusLine.title = notice }
        }
    }

    // MARK: Missed answers

    /// Reads in the background how many answers were missed. Without missed ones the entry is
    /// gray. If the list is not readable, it stays clickable: the click then reports the reason
    private func missedRead() {
        hook(["missed", "--json"]) { run in
            let json = run.json
            guard let list = json["entries"] as? [[String: Any]] else {
                self.missedEntry.title = Texts.missed(nil)
                self.missedEntry.toolTip = run.rc == 0 ? Texts.missedCoreTooOld
                    : run.message
                self.missedEntry.action = #selector(self.missed)
                return
            }
            let running = json["running"] as? Bool == true
            if running != self.missedActive {
                self.missedActive = running
                self.historyFill()
            }
            self.missedEntry.title = running ? Texts.missedRunning
                : Texts.missed(list.count)
            self.missedEntry.toolTip = Texts.missedHelp(
                skipped: json["skipped"] as? Int ?? 0)
            self.missedEntry.action = running || list.isEmpty ? nil
                : #selector(self.missed)
        }
    }

    /// A new core always says a sentence; a core without the command ends silently with 0
    @objc private func missed() {
        hook(["missed"]) { run in
            if run.rc != 0 {
                self.report(Texts.errorTitle, run.message)
            } else if run.out.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                self.report(Texts.errorTitle, Texts.missedCoreTooOld)
            }
        }
    }

    // MARK: History

    /// Reads the history in the background; the result comes on the main thread. Empty and
    /// broken are told apart by the field entries: if it is missing (error, core without
    /// history), the history counts as not readable
    private func historyRead() {
        guard !historyReading else { return }
        historyReading = true
        hook(["history", "--json", "--count", String(Identity.historyInMenu)]) { run in
            self.historyReading = false
            let json = run.json
            let new = json["entries"] as? [[String: Any]]
            let error: String? = new == nil
                ? (json.isEmpty && run.rc == 0 ? Texts.historyNoReply : run.message) : nil
            let more = json["more"] as? Int ?? 0
            let changed = error != self.historyError || more != self.historyMore
                || MenuBar.historyKey(new) != MenuBar.historyKey(self.history)
            guard changed else { return }
            self.history = new ?? self.history
            self.historyError = error
            self.historyMore = more
            self.historyFill()
        }
    }

    /// What makes up an entry in the menu: ID, time, whether it stayed silent and whether the
    /// whole reply is there; otherwise an update of the core would not rebuild the menu
    private static func historyKey(_ entries: [[String: Any]]?) -> [String]? {
        entries?.map { e in
            [e["id"], e["when"], e["silent"], e["full"]].map { "\($0 ?? "")" }
                .joined(separator: "|")
        }
    }

    /// Project bold, "not played" or "project muted" italic, otherwise the font of the menu.
    /// No color: gray would be hard to read on the highlight under the mouse pointer
    private static func historyTitle(when: String, project: String, preview: String,
                                     note: String) -> NSAttributedString {
        let font = NSFont.menuFont(ofSize: 0)
        let bold = NSFontManager.shared.convert(font, toHaveTrait: .boldFontMask)
        let italic = NSFontManager.shared.convert(font, toHaveTrait: .italicFontMask)
        let title = NSMutableAttributedString()
        func part(_ text: String, _ partFont: NSFont) {
            title.append(NSAttributedString(string: text, attributes: [.font: partFont]))
        }
        part(when, font)
        if !project.isEmpty {
            part(Texts.historyGap, font)
            part(project, bold)
        }
        part(Texts.historyGap, font)
        if !note.isEmpty { part("\(note) ", italic) }
        part(preview, font)
        return title
    }

    /// Entry from history --json as a menu entry; the ID is in representedObject. Without note it
    /// says why the answer stayed silent
    private func historyRow(_ e: [String: Any], _ action: Selector,
                            note own: String? = nil) -> NSMenuItem {
        let when = e["when"] as? String ?? "", project = e["project"] as? String ?? ""
        let preview = e["preview"] as? String ?? ""
        let silent = e["silent"] as? String ?? ""
        let note = own ?? (silent.isEmpty ? ""
            : silent == Identity.silentProject ? Texts.projectMuted
            : silent == Identity.silentSolo ? Texts.projectNotInSolo : Texts.notPlayed)
        let row = entry(Texts.historyEntry(when: when, project: project, preview: preview,
                                           note: note), action)
        row.attributedTitle = MenuBar.historyTitle(when: when, project: project, preview: preview,
                                                   note: note)
        row.representedObject = e["id"] as? String
        row.toolTip = e["text"] as? String
        return row
    }

    /// "Play everything from …": the same entries, a click plays from there to the newest. Gray
    /// without a submenu while a run is playing or no history is there
    private func historySinceEntry() -> NSMenuItem {
        let e = NSMenuItem(title: Texts.historySince, action: nil, keyEquivalent: "")
        e.toolTip = missedActive ? Texts.historySinceRunning : Texts.historySinceHelp
        guard let history, !history.isEmpty, historyError == nil, !missedActive else {
            return e
        }
        let menu = NSMenu()
        for answer in history {
            menu.addItem(historyRow(answer, #selector(historySincePlay(_:))))
        }
        e.submenu = menu
        return e
    }

    /// Never empty: an empty submenu closes at once
    private func historyFill() {
        historyMenu.removeAllItems()
        func gray(_ title: String, _ tip: String? = nil) {
            let e = NSMenuItem(title: title, action: nil, keyEquivalent: "")
            e.toolTip = tip
            historyMenu.addItem(e)
        }
        if let historyError {
            gray(Texts.historyUnreadable, historyError)
        }
        if let history {
            if history.isEmpty && historyError == nil { gray(Texts.historyEmpty) }
            for e in history {
                let item = historyRow(e, #selector(historyPlay(_:)))
                historyMenu.addItem(item)
                // An older core delivers no field full: then no alternative
                guard let full = e["full"] as? Bool else { continue }
                item.toolTip = [e["text"] as? String, Texts.fullTip].compactMap { $0 }
                    .joined(separator: "\n\n")
                // Alternative right behind it, visible while ⌥ is held. Without the whole reply
                // gray, so that ⌥ does not silently do nothing
                let other = full ? Texts.readInFull : Texts.shortVersionOnly
                let alternative = historyRow(e, #selector(historyFull(_:)), note: other)
                alternative.isAlternate = true
                alternative.keyEquivalentModifierMask = .option
                if !full { alternative.action = nil }
                historyMenu.addItem(alternative)
            }
            if historyMore > 0 { gray(Texts.historyMore(historyMore)) }
        } else if historyError == nil {
            gray(Texts.historyLoading)
        }
        historyMenu.addItem(.separator())
        historyMenu.addItem(historySinceEntry())
        historyMenu.addItem(entry(Texts.historyDelete, #selector(historyDelete)))
    }

    // MARK: Projects muted for a while

    /// Reads the projects in the background, as historyRead. If the field projects is missing,
    /// the list is not readable; a core without the command ends silently with 0 and without JSON
    private func projectsRead() {
        guard !projectsReading else { return }
        projectsReading = true
        hook(["projects", "--json"]) { run in
            self.projectsReading = false
            let json = run.json
            let new = json["projects"] as? [[String: Any]]
            let error: String? = new == nil
                ? (json.isEmpty && run.rc == 0 ? Texts.projectsCoreTooOld
                   : (json["error"] as? String ?? run.message)) : nil
            let more = json["more"] as? Int ?? 0
            let soloUntil = (json["solo_until"] as? NSNumber).map {
                Date(timeIntervalSince1970: $0.doubleValue) }
            let changed = error != self.projectsError || more != self.projectsMore
                || soloUntil != self.projectsSoloUntil
                || MenuBar.projectsKey(new) != MenuBar.projectsKey(self.projects)
            guard changed else { return }
            self.projects = new ?? self.projects
            self.projectsError = error
            self.projectsMore = more
            self.projectsSoloUntil = soloUntil
            self.projectsFill()
        }
    }

    /// Everything the entries show; if any of it changes, projectsRead fills anew
    private static func projectsKey(_ entries: [[String: Any]]?) -> [String]? {
        entries?.map { e in
            [e["name"], e["muted_until"], e["last"], e["solo"], e["silent"]]
                .map { "\($0 ?? "")" }.joined(separator: "|")
        }
    }

    /// Whether the project is in solo (field solo of projects --json)
    private static func inSolo(_ e: [String: Any]) -> Bool {
        e["solo"] as? Bool == true
    }

    /// Deadline of a project from the JSON; nil if it sounds
    private static func mutedUntil(_ e: [String: Any]) -> Date? {
        (e["muted_until"] as? NSNumber).map { Date(timeIntervalSince1970: $0.doubleValue) }
    }

    /// Time of the latest answer of a project from the JSON; nil without
    private static func last(_ e: [String: Any]) -> Date? {
        (e["last"] as? NSNumber).map { Date(timeIntervalSince1970: $0.doubleValue) }
    }

    /// Duration for which a click on a project mutes (head of the menu)
    private var projectDuration: Int {
        let chosen = UserDefaults.standard.integer(forKey: Identity.projectDuration)
        return Identity.muteMinutes.contains(chosen) ? chosen : Identity.projectDurationDefault
    }

    /// Name on the left, on the right in the same line until when muted or when last spoken,
    /// through a right-aligned tab stop. No color, as in the history
    private static func projectTitle(_ name: String, _ column: String) -> NSAttributedString {
        let paragraph = NSMutableParagraphStyle()
        paragraph.tabStops = [NSTextTab(textAlignment: .right, location: Identity.projectColumn)]
        let font = NSFont.menuFont(ofSize: 0)
        let title = NSMutableAttributedString(string: name, attributes: [
            .font: font, .paragraphStyle: paragraph])
        if !column.isEmpty {
            title.append(NSAttributedString(string: "\t\(column)", attributes: [
                .font: NSFont.menuFont(ofSize: font.pointSize - 1), .paragraphStyle: paragraph]))
        }
        return title
    }

    /// Head with the duration, below it one entry per project: a click mutes it for this
    /// duration or unmutes it again. A check mark means muted. With ⌥ every entry becomes solo
    /// (alternative right behind it); which project is in solo or silent because of solo is said
    /// by the right column, the same in both entries. While solo applies, "End solo" stands at
    /// the very top. Never empty: an empty submenu closes at once
    private func projectsFill() {
        projectsMenu.removeAllItems()
        func gray(_ title: String, _ tip: String? = nil) {
            let e = NSMenuItem(title: title, action: nil, keyEquivalent: "")
            e.toolTip = tip
            projectsMenu.addItem(e)
        }
        let entries = projects ?? []
        let muted = entries.filter { MenuBar.mutedUntil($0) != nil }.count
        let soloUntil = projectsSoloUntil.flatMap { $0 > Date() ? $0 : nil }
        projectsEntry.title = Texts.projectsTitle(muted: muted, soloUntil: soloUntil)
        let duration = projectDuration
        if soloUntil != nil {
            projectsMenu.addItem(entry(Texts.soloEnd, #selector(soloEnd)))
            projectsMenu.addItem(.separator())
        }
        gray(Texts.projectsNotice, Texts.projectsNoticeTip)
        let durationMenu = NSMenu()
        for minutes in Identity.muteMinutes {
            let e = entry(Texts.muteDuration(minutes), #selector(projectDurationChosen(_:)))
            e.representedObject = minutes
            e.state = minutes == duration ? .on : .off
            durationMenu.addItem(e)
        }
        let durationEntry = NSMenuItem(title: Texts.projectsDuration(duration), action: nil,
                                       keyEquivalent: "")
        durationEntry.submenu = durationMenu
        projectsMenu.addItem(durationEntry)
        projectsMenu.addItem(.separator())
        if let projectsError { gray(Texts.projectsUnreadable, projectsError) }
        if projects == nil && projectsError == nil { gray(Texts.historyLoading) }
        if projects != nil && entries.isEmpty && projectsError == nil { gray(Texts.projectsEmpty) }
        let now = Date()
        for e in entries {
            guard let name = e["name"] as? String, !name.isEmpty else { continue }
            let until = MenuBar.mutedUntil(e)
            let solo = MenuBar.inSolo(e)
            let last = MenuBar.last(e).map {
                Texts.projectLast(ago: now.timeIntervalSince($0)) } ?? ""
            let column: String
            if let until {
                column = Texts.projectUntil(until)
            } else if e["silent"] as? String == Identity.silentSolo {
                // Silent because of solo; when it last spoke shows who may be waiting
                column = Texts.projectSilent(last)
            } else if !speakingProject.isEmpty
                        && name.caseInsensitiveCompare(speakingProject) == .orderedSame {
                column = Texts.projectSpeaking
            } else if solo {
                column = Texts.projectSolo
            } else {
                column = last
            }
            let item = entry(name, #selector(projectToggle(_:)))
            item.attributedTitle = MenuBar.projectTitle(name, column)
            item.state = until == nil ? .off : .on
            item.representedObject = ["name": name, "mute": until != nil] as [String: Any]
            item.toolTip = until == nil ? Texts.projectTipMute(duration) : Texts.projectTipUnmute
            projectsMenu.addItem(item)
            // Alternative right behind it, visible while ⌥ is held; the same column and the same
            // check mark, so that ⌥ says nothing different about the state
            let title = Texts.soloEntry(name, off: solo)
            let alternative = entry(title, #selector(projectSoloToggle(_:)))
            alternative.attributedTitle = MenuBar.projectTitle(title, column)
            alternative.state = item.state
            alternative.isAlternate = true
            alternative.keyEquivalentModifierMask = .option
            alternative.representedObject = ["name": name, "solo": solo] as [String: Any]
            alternative.toolTip = solo ? Texts.soloTipOff
                : Texts.soloTipAdd(duration, running: soloUntil != nil)
            projectsMenu.addItem(alternative)
        }
        if projectsMore > 0 { gray(Texts.projectsMore(projectsMore)) }
        if muted > 0 {
            projectsMenu.addItem(.separator())
            projectsMenu.addItem(entry(Texts.allUnmuted, #selector(allProjectsUnmute)))
        }
    }

    @objc private func projectDurationChosen(_ sender: NSMenuItem) {
        guard let minutes = sender.representedObject as? Int else { return }
        UserDefaults.standard.set(minutes, forKey: Identity.projectDuration)
        projectsFill()
    }

    /// Muted for the chosen duration or unmuted again, depending on the check mark
    @objc private func projectToggle(_ sender: NSMenuItem) {
        guard let choice = sender.representedObject as? [String: Any],
              let name = choice["name"] as? String else { return }
        let arguments = choice["mute"] as? Bool == true ? ["project-unmute", name]
            : ["project-mute", name, "\(projectDuration)\(Identity.muteUnit)"]
        hook(arguments) { run in self.projectSwitched(run) }
    }

    @objc private func allProjectsUnmute() {
        hook(["project-unmute", "--all"]) { run in self.projectSwitched(run) }
    }

    /// With ⌥: into solo or out of it. If solo already applies, without a duration, so that the
    /// shared deadline stays; otherwise with the duration at the top of the menu
    @objc private func projectSoloToggle(_ sender: NSMenuItem) {
        guard let choice = sender.representedObject as? [String: Any],
              let name = choice["name"] as? String else { return }
        let running = projectsSoloUntil.map { $0 > Date() } ?? false
        let arguments = choice["solo"] as? Bool == true ? ["project-solo-off", name]
            : running ? ["project-solo", name]
            : ["project-solo", name, "\(projectDuration)\(Identity.muteUnit)"]
        hook(arguments) { run in self.projectSwitched(run) }
    }

    @objc private func soloEnd() {
        hook(["project-solo-off", "--all"]) { run in self.projectSwitched(run) }
    }

    /// A new core always says a sentence; a core without the commands ends silently with 0
    private func projectSwitched(_ run: Run) {
        if run.rc != 0 {
            report(Texts.errorTitle, run.message)
        } else if run.out.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            report(Texts.errorTitle, Texts.projectsCoreTooOld)
        }
        projectsRead()
    }

    @objc private func historyFull(_ sender: NSMenuItem) {
        guard let id = sender.representedObject as? String else { return }
        hook(["replay", "--full", "--id", id])
    }

    @objc private func historyPlay(_ sender: NSMenuItem) {
        guard let id = sender.representedObject as? String else { return }
        hook(["replay", "--id", id])
    }

    /// A core with missed but without this option ends with 2, one entirely without it silently with 0
    @objc private func historySincePlay(_ sender: NSMenuItem) {
        guard let id = sender.representedObject as? String else { return }
        hook(["missed", "--since-id", id]) { run in
            if run.rc == 2 || (run.rc == 0 && run.out.trimmingCharacters(
                in: .whitespacesAndNewlines).isEmpty) {
                self.report(Texts.errorTitle, Texts.historySinceCoreTooOld)
            } else if run.rc != 0 {
                self.report(Texts.errorTitle, run.message)
            }
        }
    }

    @objc private func historyDelete() {
        let alert = NSAlert()
        alert.messageText = Texts.historyDeleteTitle
        alert.informativeText = Texts.historyDeleteText
        alert.addButton(withTitle: Texts.delete)
        alert.addButton(withTitle: Texts.cancel)
        NSApp.activate(ignoringOtherApps: true)
        guard alert.runModal() == .alertFirstButtonReturn else { return }
        hook(["history", "--delete", "--json"]) { run in
            // Success only with deleted: a core without history would otherwise end silently with 0
            guard run.json["deleted"] != nil else {
                return self.report(Texts.errorTitle,
                                   run.json.isEmpty && run.rc == 0 ? Texts.historyNoReply
                                                                   : run.message)
            }
            self.history = []
            self.historyMore = 0
            self.historyError = nil
            self.historyFill()
        }
    }

    /// Voice and tempo that apply in the title; without settings read only the name, instead
    /// of silently showing the default
    private func valuesInTitle() {
        guard tempoKnown else {
            voicesEntry.title = Texts.voice
            tempoEntry.title = Texts.tempo
            return
        }
        voicesEntry.title = Texts.withValue(Texts.voice, voice)
        let value: String
        if tempoInvalid {
            value = Texts.invalid
        } else if let number = Double(tempo ?? Identity.sampleTempo) {
            value = Texts.tempoNumber(number)
        } else {
            value = tempo ?? ""
        }
        tempoEntry.title = Texts.withValue(Texts.tempo, value)
    }

    private static func equal(_ a: Double, _ b: Double) -> Bool { abs(a - b) < 0.001 }
    private static let defaultTempo = Double(Identity.sampleTempo) ?? 1.0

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
        // An older core reports no project; then it stays at "Service is speaking"
        let project = status?["ok"] as? Bool == true ? status?["project"] as? String ?? "" : ""
        if project != speakingProject {
            speakingProject = project
            projectsFill()
        }
        guard let status, status["ok"] as? Bool == true else {
            statusLine.title = hookState?.reason == nil ? Texts.serviceOff : Texts.hooksUnknown
            statusLine.toolTip = hookState?.reason
            return
        }
        var phase: String
        switch (status["state"] as? String, status["speaking"] as? Bool) {
        case ("ready", true):
            phase = project.isEmpty ? Texts.serviceSpeaking : Texts.serviceSpeakingProject(project)
        case ("ready", _): phase = Texts.serviceReady
        case ("loading", _): phase = Texts.serviceLoading
        default: phase = Texts.serviceError
        }
        // If the service loads, fails or pauses, that comes first; the reason is then in the tooltip
        var help = hookState?.reason ?? ""
        if !help.isEmpty && status["state"] as? String == "ready" { phase = Texts.hooksUnknown }
        // In the pause while the microphone is busy the service names the programs; an older
        // core does not know the field
        if let microphone = status["microphone"] as? [String: Any],
           let busy = microphone["busy"] as? [String], !busy.isEmpty {
            phase = Texts.servicePaused(busy)
        }
        // Only with headphones, and none are there: otherwise that looks like a defect
        if let headphones = status["headphones"] as? [String: Any],
           headphones["on"] as? Bool == true, headphones["present"] as? Bool == false {
            phase = Texts.headphonesMissing
        }
        // The pause by hand comes first: only that one the user ends
        if let pause = status["pause"] as? [String: Any] {
            phase = Texts.servicePausedByHand(waiting: pause["waiting"] as? Int ?? 0,
                                              questions: pause["questions"] as? Int ?? 0)
        }
        // A failing or hanging audio output comes first: every reply that should play here stays
        // silent. An older core does not know the field
        if let output = status["output"] as? [String: Any],
           output["failing"] as? Bool == true || output["hung"] as? Bool == true {
            let since = (output["since_ms"] as? Double)
                .map { Date(timeIntervalSince1970: $0 / 1000) }
            phase = Texts.outputFailing(since)
            help = Texts.outputFailingHelp
        }
        // If coreaudiod itself hangs, "Quit service" does not help
        if (status["core_audio"] as? [String: Any])?["hung"] as? Bool == true {
            phase = Texts.coreAudioStatus
            help = Texts.coreAudioStatusHelp
        }
        let version = status["version"] as? String ?? ""
        let fromApp = (status["core"] as? String ?? "").contains(".app/Contents/Resources/")
        // Visible only the state; version and origin of the core for troubleshooting in the tooltip
        statusLine.title = phase
        coreState = [version, fromApp ? Texts.fromTheApp : Texts.fromTheClone]
            .filter { !$0.isEmpty }.joined(separator: " · ")
        statusLine.toolTip = [help, coreState].filter { !$0.isEmpty }.joined(separator: "\n")
    }

    /// Which core speaks: the one the hooks point to (check --json, hooks_core), else the
    /// bundle. Plus voice and tempo from the lines of check. If that cannot be determined,
    /// everything stays as it was: otherwise the app would silently speak with another core and the
    /// default voice
    private func coreDetermine(done: @escaping () -> Void = {}) {
        let bundle = Core.bundle
        let start = reading
        Call.start(bundle.process(bundle.hookScript, ["check", "--json"])) { run in
            let hooks = HookState(run)
            self.hookState = hooks
            self.core = hooks.core(previous: self.core)
            // After a choice in the menu this result shows an old state
            if self.reading == start && hooks.settingsApply(run.json, read: self.tempoKnown) {
                self.settingsRead(run.json)
            }
            self.selectionShare()
            done()
        }
    }

    /// Core, voice and tempo for the actions of the Shortcuts app
    private func selectionShare() {
        SelectionState.shared.set(Selection(core: core, voice: voice, tempo: sampleTempo))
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
    static func applied(_ json: [String: Any], chosen: String?,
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

    /// Mute with a deadline from now on, even if it is muted already. A core before this
    /// version swallows the duration and ends quietly with 0; a new one always says a sentence
    @objc private func muteFor(_ sender: NSMenuItem) {
        guard let minutes = sender.representedObject as? Int else { return }
        hook(["key-mute", "\(minutes)\(Identity.muteUnit)"]) { run in
            if run.rc != 0 {
                self.report(Texts.errorTitle, run.message)
            } else if run.out.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                self.report(Texts.errorTitle, Texts.muteCoreTooOld)
            }
        }
    }

    /// Let answers finish on or off; menuWillOpen reads the check mark from the file
    @objc private func letFinishToggle() {
        hook(["let-finish", ServiceState.letFinishOn() ? "off" : "on", "--json"]) { run in
            if run.json["let_finish"] is Bool { return }
            self.report(Texts.errorTitle,
                        run.rc != 0 ? run.message : Texts.letFinishCoreTooOld)
        }
    }

    /// Pause while the microphone is busy on or off; menuWillOpen reads the check mark from the
    /// file. A core without the command ends silently with 0 and without JSON, as with the volume
    @objc private func microphoneToggle() {
        hook(["microphone", ServiceState.microphoneOn() ? "off" : "on", "--json"]) { run in
            if run.json["microphone"] is Bool { return }
            self.report(Texts.errorTitle,
                        run.rc != 0 ? run.message : Texts.microphoneCoreTooOld)
        }
    }

    /// Speak only with headphones on or off; menuWillOpen reads the check mark from the file
    @objc private func headphonesToggle() {
        headphonesCall(ServiceState.headphonesOnlyOn() ? "off" : "on")
    }

    /// Remember the current output device as headphones or forget it again
    @objc private func headphonesDeviceToggle() {
        headphonesCall(headphonesDeviceEntry.state == .on ? "device-off" : "device-on")
    }

    private func headphonesCall(_ action: String) {
        hook(["headphones", action, "--json"]) { run in
            if run.json["headphones"] is Bool { return }
            self.report(Texts.errorTitle,
                        run.rc != 0 ? run.message : Texts.headphonesCoreTooOld)
        }
    }

    /// Asks where the sound would go now only while the switch is on
    private func headphonesRead() {
        guard ServiceState.headphonesOnlyOn() else {
            headphonesDeviceEntry.isHidden = true
            return
        }
        hook(["headphones", "--json"]) { run in
            let json = run.json
            let confirmed = json["confirmed"] as? Bool == true
            let device = json["device"] as? String ?? ""
            self.headphonesDeviceEntry.title = Texts.headphonesDevice(device)
            self.headphonesDeviceEntry.state = confirmed ? .on : .off
            self.headphonesDeviceEntry.isHidden = device.isEmpty
                || !(confirmed || json["present"] as? Bool == false)
        }
    }

    /// Stock of fixed announcements on or off; menuWillOpen reads the check mark from the file
    @objc private func stockToggle() {
        hook(["stock", ServiceState.stockOn() ? "off" : "on", "--json"]) { run in
            if run.json["stock"] is Bool { return }
            self.report(Texts.errorTitle, run.rc != 0 ? run.message : Texts.stockCoreTooOld)
        }
    }

    @objc private func stockRedoLast() { stockDelete("redo-last") }

    @objc private func stockRedoAll() { stockDelete("clear") }

    /// Delete recordings; the service records them anew the next time they occur
    private func stockDelete(_ action: String) {
        hook(["stock", action, "--json"]) { run in
            guard let count = run.json["deleted"] as? Int else {
                return self.report(Texts.errorTitle,
                                   run.rc != 0 ? run.message : Texts.stockCoreTooOld)
            }
            self.report(Texts.stockRedoTitle, Texts.stockDeleted(count))
        }
    }

    /// Show the speech marker in apps on or off; menuWillOpen reads the check mark from the
    /// file. If the hook MessageDisplay is missing, the app says how it gets added: without it
    /// the switch has no effect. A core without the command ends silently with 0 and without JSON
    @objc private func markerToggle() {
        hook(["marker", ServiceState.markerOn() ? "off" : "on", "--json"]) { run in
            guard let on = run.json["marker"] as? Bool else {
                self.report(Texts.errorTitle, run.rc != 0 ? run.message : Texts.markerCoreTooOld)
                return
            }
            if on, run.json["registered"] as? Bool == false {
                self.report(Texts.marker, Texts.markerWithoutHook)
            }
        }
    }

    /// Lower other sounds on or off; then the ducker starts or stops the watch. A core without
    /// the command ends silently with 0 and without JSON
    @objc private func duckToggle() {
        hook(["duck", ServiceState.duckOn() ? "off" : "on", "--json"]) { run in
            self.ducker.reconcile()
            self.duckShow()
            if run.json["duck"] is Bool { return }
            self.report(Texts.errorTitle, run.rc != 0 ? run.message : Texts.duckCoreTooOld)
        }
    }

    /// Set up shortcuts for SoundSource: the core makes and signs them, Shortcuts shows the
    /// import, then the core calls them once. That takes until the user has confirmed both
    /// imports; until then the entry is disabled. The watch sees the shortcuts within
    /// SHORTCUTS_ROUND (duck.py) and reports them, then the entry disappears
    @objc private func shortcutsSetUp() {
        guard !shortcutsRunning else { return }
        reportAndWait(Texts.shortcutsTitle, Texts.shortcutsImport)
        shortcutsRunning = true
        duckShow()
        hook(["duck", "shortcuts", "--json"]) { run in
            self.shortcutsRunning = false
            self.duckShow()
            if run.json["shortcuts"] is Bool {
                self.report(Texts.shortcutsTitle, run.message)
            } else {
                self.report(Texts.errorTitle,
                            run.rc == 2 ? Texts.duckCoreTooOld : run.message)
            }
        }
    }

    /// Restart coreaudiod on a click: first the warning, then the password dialog of macOS.
    /// Whether it helped, the service says afterwards; the app reports only a cancel and errors
    @objc private func coreAudioRestart() {
        guard !coreAudioRunning else { return }
        let alert = NSAlert()
        alert.alertStyle = .warning
        alert.messageText = Texts.coreAudioRestartTitle
        alert.informativeText = Texts.coreAudioRestartText
        alert.addButton(withTitle: Texts.restart)
        alert.addButton(withTitle: Texts.cancel)
        NSApp.activate(ignoringOtherApps: true)
        guard alert.runModal() == .alertFirstButtonReturn else { return }
        // It may have resolved itself during the warning; then the restart would only cut the sound
        state.read()
        guard state.coreAudioHung == true else { return }
        coreAudioRunning = true
        coreAudioShow()
        Call.start(CoreAudioRestart.process()) { run in
            self.coreAudioRunning = false
            self.coreAudioShow()
            if run.rc == 0 { return }
            if CoreAudioRestart.cancelled(run) {
                self.report(Texts.coreAudioCancelled, "")
            } else if run.error.contains("(\(CoreAudioRestart.notFound))") {
                self.report(Texts.errorTitle, Texts.coreAudioMissing)
            } else {
                self.report(Texts.errorTitle, "\(run.message)\n\n\(Texts.coreAudioByHand)")
            }
        }
    }

    @objc private func notificationToggle() {
        notification.toggle { reason in
            self.coreAudioShow()
            if let reason { self.report(Texts.coreAudioNotify, reason) }
        }
    }

    @objc private func duckLevelChosen(_ sender: NSSlider) {
        duckLevelWrite(sender.integerValue)
    }

    /// As volumeWrite: at most one call at a time, the last value waits. The watch reads the
    /// file every round, so a new value applies within 0.2 s, also while speaking
    private func duckLevelWrite(_ value: Int) {
        guard !duckLevelRunning else {
            duckLevelPending = value
            return
        }
        duckLevelRunning = true
        hook(["duck-level", String(value), "--json"]) { run in
            self.duckLevelRunning = false
            if let pending = self.duckLevelPending {
                self.duckLevelPending = nil
                return self.duckLevelWrite(pending)
            }
            if run.json["duck_level"] is Int { return }
            self.duckLevelSlider.integerValue = ServiceState.duckLevelRead()
            self.item.menu?.cancelTracking()
            let text = run.rc != 0 ? run.message : Texts.duckCoreTooOld
            DispatchQueue.main.async { self.report(Texts.errorTitle, text) }
        }
    }

    @objc private func volumeChosen(_ sender: NSSlider) {
        volumeWrite(sender.integerValue)
    }

    /// Writes the volume through the core; the service takes it over while playing within about
    /// 0.3 s. A core without the command ends silently with 0 and without JSON (argparse in main
    /// of the hook script); then the app reports that and sets the slider to the value read
    private func volumeWrite(_ value: Int) {
        guard !volumeRunning else {
            volumePending = value
            return
        }
        volumeRunning = true
        hook(["volume", String(value), "--json"]) { run in
            self.volumeRunning = false
            if let pending = self.volumePending {
                self.volumePending = nil
                return self.volumeWrite(pending)
            }
            if run.json["volume"] is Int { return }
            self.volumeSlider.integerValue = ServiceState.volumeRead()
            // The menu stays open at the slider; the notice comes only once it is closed
            self.item.menu?.cancelTracking()
            let text = run.rc != 0 ? run.message : Texts.volumeCoreTooOld
            DispatchQueue.main.async { self.report(Texts.errorTitle, text) }
        }
    }

    /// A new core always says a sentence; a core without the command ends silently with 0
    @objc private func pauseToggle() {
        hook(["key-pause"]) { run in
            if run.rc != 0 {
                self.report(Texts.errorTitle, run.message)
            } else if run.out.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                self.report(Texts.errorTitle, Texts.pauseCoreTooOld)
            }
        }
    }

    @objc private func stop() { hook(["key-stop"]) }
    @objc private func replay() { hook(["replay"]) }

    @objc private func hotkeysShow() { hotkeysWindow.show() }

    /// A shortcut does the same as the entry in the menu
    private func hotkeyPressed(_ command: HotkeyCommand) {
        Quitting.used = true
        switch command {
        case .stop: stop()
        case .pause: pauseToggle()
        case .replay: replay()
        case .mute: muteToggle()
        }
    }

    @objc private func voiceChoose(_ sender: NSMenuItem) {
        let name = sender.title
        reading += 1
        hook(["set", "SPEAK_VOICE=\(name)", "--json"]) { run in
            guard run.rc == 0 else { return self.report(Texts.errorTitle, run.message) }
            let json = run.json
            let (effective, takesEffect) = MenuBar.applied(json, chosen: name, previous: self.voice)
            self.voice = effective ?? Identity.defaultVoice
            self.selectionShare()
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
                self.selectionShare()
                self.sample()
                return
            }
            self.selectionShare()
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
            // Without the field the check did not run, for instance because the registered clone is
            // gone
            guard let problems = json["problems"] as? Int else {
                return self.report(Texts.errorTitle, run.message)
            }
            self.report(Texts.checkTitle,
                        ([problems == 0 ? Texts.checkAllPresent : Texts.checkProblems(problems)]
                         + lines).joined(separator: "\n"))
        }
    }

    @objc private func remove() {
        let bundle = Core.bundle
        Call.start(bundle.process(bundle.hookScript, ["unregister", "--json"])) { run in
            let json = run.json
            guard run.rc == 0 else {
                let conflicts = json["conflicts"] as? [String] ?? []
                return self.report(Texts.errorTitle, conflicts.isEmpty
                    ? run.message : conflicts.joined(separator: "\n"))
            }
            guard json["change"] as? Bool == true else {
                return self.report(Texts.removeTitle, Texts.removeNothing)
            }
            let checkValue = json["check_value"] as? String ?? ""
            Dialog.open { self.removeAsk(checkValue) }
        }
    }

    private func removeAsk(_ checkValue: String) {
        let bundle = Core.bundle
        let alert = NSAlert()
        alert.messageText = Texts.removeTitle
        alert.informativeText = Texts.removeText
        alert.addButton(withTitle: Texts.remove.replacingOccurrences(of: " …", with: ""))
        alert.addButton(withTitle: Texts.cancel)
        NSApp.activate(ignoringOtherApps: true)
        guard alert.runModal() == .alertFirstButtonReturn else { return }
        Call.start(bundle.process(bundle.hookScript,
                                  ["unregister", "--apply", checkValue, "--json"])) { run in
            self.report(run.rc == 0 ? Texts.removed : Texts.errorTitle,
                        run.rc == 0 ? "" : run.message)
            self.coreDetermine()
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
        alert.informativeText = coreState.isEmpty ? Texts.aboutText
            : "\(Texts.aboutText)\n\n\(Texts.serviceStatus(coreState))"
        alert.addButton(withTitle: Texts.ok)
        alert.addButton(withTitle: Texts.sourceCode)
        NSApp.activate(ignoringOtherApps: true)
        if alert.runModal() == .alertSecondButtonReturn {
            NSWorkspace.shared.open(URL(string: "\(Identity.repo)/tree/v\(version)")!)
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
        Dialog.open { self.updateShow(new, page) }
    }

    private func updateShow(_ new: String, _ page: String) {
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

    /// The same report comes only once as long as it is open: a shortcut can be pressed several
    /// times while it waits. Different reports follow one another
    private func report(_ title: String, _ text: String) {
        guard openReports.insert(title + text).inserted else { return }
        Dialog.open {
            self.reportAndWait(title, text)
            self.openReports.remove(title + text)
        }
    }

    /// Returns only when the report is closed
    private func reportAndWait(_ title: String, _ text: String) {
        let alert = NSAlert()
        alert.messageText = title
        alert.informativeText = text
        alert.addButton(withTitle: Texts.ok)
        NSApp.activate(ignoringOtherApps: true)
        alert.runModal()
    }
}
