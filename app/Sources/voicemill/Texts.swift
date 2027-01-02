// Texts.swift - all visible texts of the app
//
// Collected in one place; these are the texts the port rewrites.
import Foundation

enum Texts {
    static let symbolDescription = "voicemill"
    static let startFailed = "voicemill: start failed"

    // Menu
    static let serviceOff = "Service off, starts with the first answer"
    static let serviceLoading = "Service is loading the model"
    /// Status line when it is open which installation Claude Code calls; the reason is in the
    /// tooltip
    static let hooksUnknown = "Conversation mode cannot be checked"
    static let serviceReady = "Service ready"
    static let serviceSpeaking = "Service is speaking"
    /// Status line with the project of the answer that is playing: "Service is speaking: Notes"
    static func serviceSpeakingProject(_ project: String) -> String {
        "\(serviceSpeaking): \(project)"
    }
    /// Status line in the pause while the microphone is busy: "Paused, microphone in use by zoom.us"
    static func servicePaused(_ programs: [String]) -> String {
        programs.isEmpty ? "Paused, microphone in use"
            : "Paused, microphone in use by \(programs.joined(separator: ", "))"
    }
    /// Status line in the pause by hand: "Paused, 4 waiting, 1 question"
    static func servicePausedByHand(waiting: Int, questions: Int) -> String {
        var parts = ["Paused"]
        if waiting > 0 { parts.append("\(waiting) waiting") }
        if questions > 0 {
            parts.append(questions == 1 ? "1 question" : "\(questions) questions")
        }
        return parts.joined(separator: ", ")
    }
    static let serviceError = "Service reports an error"
    /// Status line while the service reports the audio output as failing (field output in the
    /// status): "Audio output failing since 09:38, replies here stay silent"
    static func outputFailing(_ since: Date?) -> String {
        guard let since else { return "Audio output failing, replies here stay silent" }
        let format = DateFormatter()
        format.locale = Locale(identifier: "en_US_POSIX")
        format.dateFormat = Calendar.current.isDateInToday(since) ? "HH:mm" : "MM/dd HH:mm"
        return "Audio output failing since \(format.string(from: since)), replies here stay silent"
    }
    static let outputFailingHelp = "With ⌥ \"Quit service\", the next reply starts it again"
    /// Hanging coreaudiod (field core_audio): status line, restart on a click, notification
    static let coreAudioStatus = "Core Audio hangs, no sound here"
    static let coreAudioStatusHelp = "The sound service of macOS does not respond. \"Quit "
        + "service\" does not help against that, \"\(coreAudioRestart)\" does."
    static let coreAudioRestart = "Restart Core Audio …"
    static let coreAudioRestartTitle = "Restart Core Audio?"
    static let coreAudioRestartText = "Every sound on this Mac breaks off for a moment, including "
        + "running calls and recordings. If macOS is waiting for a permission right now, for the "
        + "microphone for instance, answer that question first. After that macOS asks for your "
        + "password; voicemill neither sees nor stores it."
    static let restart = "Restart"
    /// In the password dialog; without quotation marks, the text stands in an AppleScript
    static let coreAudioPassword = "voicemill wants to restart Core Audio."
    static let coreAudioCancelled = "Cancelled, Core Audio was not restarted."
    static let coreAudioMissing = "macOS names no running process of Core Audio. It starts again "
        + "on its own; wait a moment."
    static let coreAudioByHand = "In the terminal it works with: sudo killall coreaudiod"
    static let coreAudioNotify = "Notify when Core Audio hangs"
    static let coreAudioNotifyHelp = "One notification of macOS per hang, no others"
    static let coreAudioNotifyOff = "Notify when Core Audio hangs: not allowed"
    static let coreAudioNotifyDenied = "macOS does not allow notifications from voicemill. Allow "
        + "them in the System Settings under Notifications > voicemill."
    static let coreAudioHung = "Core Audio hangs"
    static let coreAudioNotification = "Nothing plays on this Mac right now. You can restart Core "
        + "Audio in the menu of voicemill."
    static let symbolFailing = "voicemill, audio output failing"
    static let symbolSolo = "voicemill, solo"
    static let symbolNoHeadphones = "voicemill, silent without headphones"
    static let fromTheApp = "from the app"
    static let fromTheClone = "from the clone"
    static let mute = "Mute"
    /// Menu entry for mute with a deadline: "Mute until 17:30", "Mute until tomorrow 07:00",
    /// otherwise with a date, as _until_text in the hook script
    static func muteUntil(_ until: Date) -> String {
        let format = DateFormatter()
        format.locale = Locale(identifier: "en_US_POSIX")
        format.dateFormat = "HH:mm"
        let clock = format.string(from: until)
        if Calendar.current.isDateInToday(until) { return "\(mute) until \(clock)" }
        if Calendar.current.isDateInTomorrow(until) { return "\(mute) until tomorrow \(clock)" }
        format.dateFormat = "MM/dd HH:mm"
        return "\(mute) until \(format.string(from: until))"
    }
    static let muteFor = "Mute for"
    /// Entry in the menu "Mute for": "5 minutes", "1 hour", "6 hours"
    static func muteDuration(_ minutes: Int) -> String {
        if minutes % 60 != 0 { return "\(minutes) minutes" }
        return minutes == 60 ? "1 hour" : "\(minutes / 60) hours"
    }
    /// Projects muted for a while: "Projects", with muted ones "Projects (1 muted)", with solo
    /// "Projects (solo until 17:30)"
    static let projects = "Projects"
    static func projectsTitle(muted: Int, soloUntil: Date? = nil) -> String {
        if let soloUntil { return "\(projects) (solo \(projectUntil(soloUntil)))" }
        return muted == 0 ? projects : "\(projects) (\(muted) muted)"
    }
    /// Head of the menu "Projects": what a click does, and the choice of the duration
    static let projectsNotice = "A click mutes for"
    static let projectsNoticeTip = "With ⌥ a click means solo: then only projects in solo speak, "
        + "all others stay silent entirely, including questions."
    /// Solo: entry with ⌥, right column, end
    static func soloEntry(_ name: String, off: Bool) -> String {
        off ? "Solo off: \(name)" : "Solo: \(name)"
    }
    static let projectSolo = "solo"
    static func projectSilent(_ last: String) -> String {
        last.isEmpty ? "silent" : "silent · \(last)"
    }
    static let soloEnd = "End solo"
    static func soloTipAdd(_ minutes: Int, running: Bool) -> String {
        running ? "Adds the project to solo, the deadline stays"
            : "Solo for \(muteDuration(minutes)): only this project speaks, all others "
                + "stay silent entirely, including questions"
    }
    static let soloTipOff = "Takes the project out of solo; with the last one solo ends"
    static func projectsDuration(_ minutes: Int) -> String { "Duration: \(muteDuration(minutes))" }
    /// Right column per project: "until 15:40" (muted), "speaking", "4 min. ago" (unmuted)
    static func projectUntil(_ until: Date) -> String {
        String(muteUntil(until).dropFirst(mute.count + 1))
    }
    static let projectSpeaking = "speaking"
    static func projectLast(ago seconds: TimeInterval) -> String {
        if seconds < 60 { return "just now" }
        if seconds < 3600 { return "\(Int(seconds / 60)) min. ago" }
        return "\(Int(seconds / 3600)) hr. ago"
    }
    /// Tooltip per project: what a click on it does
    static func projectTipMute(_ minutes: Int) -> String {
        "A click mutes for \(muteDuration(minutes)); questions still come through"
    }
    static let projectTipUnmute = "A click unmutes again"
    static let allUnmuted = "Unmute all"
    static let projectsEmpty = "No answers in the last 24 hours"
    static let projectsUnreadable = "Projects not readable"
    static func projectsMore(_ n: Int) -> String { "and \(n) more" }
    static let projectsCoreTooOld = "The registered installation does not know muted projects "
        + "yet. Update it or switch the conversation mode to the app."
    static let pause = "Pause"
    static let resume = "Resume"
    static let pauseHelp = "Holds what speaks and waits on this Mac. \"Resume\" starts the "
        + "interrupted sentence from the beginning. After 30 minutes the pause ends, and waiting "
        + "answers then count as missed."
    static let pauseCoreTooOld = "The registered installation does not know the pause yet. "
        + "Update it or switch the conversation mode to the app."
    static let stop = "Stop"
    static let stopHelp = "A right-click on the symbol in the menu bar does the same"
    static let replay = "Replay"
    /// With the count, nil as long as it has not been read
    static func missed(_ count: Int?) -> String {
        guard let count else { return "Play missed answers" }
        return count == 0 ? "Nothing missed" : "Play missed answers (\(count))"
    }
    static let missedRunning = "Playing several answers"
    static func missedHelp(skipped: Int) -> String {
        "Plays the last answer of every session from the past twelve hours if it stayed silent "
            + "because nobody was there, the device was muted or no headphones were connected. "
            + "Stop ends it."
            + (skipped == 0 ? "" : " Left out from silent projects: \(skipped).")
    }
    static let missedCoreTooOld = "The registered installation cannot play missed answers yet. "
        + "Update it or switch the conversation mode to the app."
    static let history = "History"
    static let historyLoading = "Loading …"
    static let historyEmpty = "Nothing spoken yet"
    static let historyUnreadable = "History not readable"
    static let historyNoReply = "The registered installation does not know a history yet. "
        + "Update it or switch to the app in the conversation mode."
    static let historySince = "Play everything from …"
    static let historySinceHelp = "Plays all answers from the chosen one to the newest, also those "
        + "already heard. Interim sentences, announcements and silent projects stay out. Stop ends it."
    static let historySinceRunning = "Several answers are playing already, Stop ends that."
    static let historySinceCoreTooOld = "The registered installation cannot play from a point in "
        + "the history yet. Update it or switch the conversation mode to the app."
    /// Entry in the menu History: time, project and beginning of the text; note says why the
    /// answer did not sound (notPlayed: muted, no device in use; projectMuted), empty when it
    /// sounded. As plain text for VoiceOver, the menu shows the same parts formatted
    /// (MenuBar.historyTitle)
    static let historyGap = "   "
    static let notPlayed = "(not played)"
    static let projectMuted = "(project muted)"
    static let projectNotInSolo = "(solo)"
    /// With ⌥ every entry becomes the whole reply (replay --full); without it only the short
    /// version is in the history (older entry, job of another device)
    static let readInFull = "(read in full)"
    static let shortVersionOnly = "(short version only)"
    static let fullTip = "With ⌥: read the whole reply aloud"
    static func historyEntry(when: String, project: String, preview: String,
                             note: String) -> String {
        [when, project, note.isEmpty ? preview : "\(note) \(preview)"]
            .filter { !$0.isEmpty }.joined(separator: historyGap)
    }
    static func historyMore(_ n: Int) -> String {
        "\(n) older in the terminal: claude_speak.py history"
    }
    static let historyDelete = "Delete history …"
    static let historyDeleteTitle = "Delete history?"
    static let historyDeleteText = "voicemill deletes the texts of all spoken answers "
        + "on this Mac, the whole replies too. This cannot be undone."
    static let delete = "Delete"
    static let voice = "Voice"
    static let tempo = "Tempo"
    /// Tempo with decimal point and two places
    static func tempoNumber(_ value: Double) -> String {
        String(format: "%.2f", value)
    }
    /// Entry in the menu Tempo
    static func tempoEntry(_ value: Double, isDefault: Bool) -> String {
        isDefault ? "\(tempoNumber(value)) (default)" : tempoNumber(value)
    }
    /// Title of a submenu with the value that applies: "Voice: coworker"
    static func withValue(_ name: String, _ value: String) -> String {
        value.isEmpty ? name : "\(name): \(value)"
    }
    static let invalid = "invalid"
    static func serviceStatus(_ state: String) -> String { "Speech service: \(state)" }
    static func tempoByHand(_ text: String) -> String { "\(text) (set by hand)" }
    static func tempoInvalid(_ text: String) -> String {
        "\(text.isEmpty ? "empty" : text) (invalid, see Check)"
    }
    static let speakSample = "Speak a sample"
    static let sampleSentence = "This is how voicemill sounds when Claude answers."
    static let conversationMode = "Conversation mode"
    static let setUp = "Set up …"
    static let check = "Check"
    static let remove = "Remove …"
    static let quitService = "Quit service"
    static let startAtLogin = "Start at login"
    /// Keyboard shortcuts: menu entry, window and reasons why one does not work
    static func hotkeys(withoutEffect: Int) -> String {
        withoutEffect == 0 ? "Keyboard shortcuts …"
            : "Keyboard shortcuts … (\(withoutEffect) without effect)"
    }
    static let hotkeysTitle = "Keyboard shortcuts"
    static let hotkeysTurnOn = "Use keyboard shortcuts in every program"
    static let pauseAndResume = "Pause and resume"
    static let hotkeyNone = "none"
    static let hotkeyPress = "Press keys …"
    static func hotkeyChange(_ command: String) -> String { "Change the shortcut for \(command)" }
    static func hotkeyClear(_ command: String) -> String { "Remove the shortcut for \(command)" }
    static let hotkeysSuggestions = "Restore suggestions"
    static let hotkeysNotice = "The shortcuts apply as long as voicemill runs in the menu bar. "
        + "If another program uses the same shortcut, usually only voicemill still reacts. "
        + "voicemill cannot detect that."
    static let hotkeyRecordingNotice = "⎋ cancels, ⌫ removes the shortcut. If a key press does not "
        + "arrive here, another program or macOS already uses it."
    static let hotkeyTooFew = "Use at least two of the keys ⌃, ⌥ and ⌘, otherwise other programs can "
        + "no longer use this shortcut. Function keys also work on their own."
    static func hotkeyDuplicate(_ command: String) -> String { "Already used for \"\(command)\"." }
    static let hotkeyFromMacOS = "macOS itself uses this one. You can change it in System Settings "
        + "under Keyboard > Keyboard Shortcuts."
    static let hotkeyTaken = "Another program has reserved this shortcut for itself."
    static func hotkeyRejected(_ status: Int32) -> String {
        "macOS does not accept this shortcut (error \(status))."
    }
    static let spaceBar = "Space"
    /// A 5 on the keypad is another key than the one in the upper row
    static func keypad(_ char: String) -> String { "\(char) (keypad)" }
    static func keyNumber(_ number: UInt32) -> String { "Key \(number)" }
    static let openLog = "Open log"
    static let about = "About voicemill"
    static let updates = "Check for updates …"
    static let quitApp = "Quit voicemill"

    // Messages
    static let ok = "OK"
    static let cancel = "Cancel"
    static let overridden = "Saved, but not in effect yet"
    static let theVoice = "The voice"
    static let theTempo = "The tempo"
    static func overriddenText(_ what: String, _ sources: [String]) -> String {
        "\(what) is in the settings file. \(sources.joined(separator: ", ")) takes precedence."
    }
    static func overriddenRemovedText(_ what: String, _ sources: [String]) -> String {
        "\(what) is no longer in the settings file. "
            + "\(sources.joined(separator: ", ")) takes precedence."
    }
    static let muteCoreTooOld = "The registered installation does not know a duration for Mute "
        + "yet. Update it or switch the conversation mode to the app."
    static let volume = "Volume"
    static let volumeCoreTooOld = "The registered installation does not know a volume yet. "
        + "Update it or switch the conversation mode to the app."
    static let letFinish = "Let answers finish"
    static let letFinishHelp = "Questions and approvals of other sessions wait until the running "
        + "answer is over. Switched off, they interrupt it after the running sentence."
    static let letFinishCoreTooOld = "The registered installation does not know \"Let answers "
        + "finish\" yet. Update it or switch the conversation mode to the app."
    static let microphone = "Pause for microphone"
    static let microphoneCoreTooOld = "The registered installation does not know the pause while "
        + "the microphone is busy yet. Update it or switch the conversation mode to the app."
    static let headphones = "Speak only with headphones"
    static let headphonesHelp = "Without headphones everything on this Mac stays silent, "
        + "questions too. \"Play missed answers\" plays what you missed. Applies from the next "
        + "answer on."
    static let headphonesMissing = "No headphones, answers here stay silent"
    /// Confirms the current output device: "EDIFIER is a pair of headphones"
    static func headphonesDevice(_ name: String) -> String { "\(name) is a pair of headphones" }
    static let headphonesDeviceHelp = "The device does not report itself as headphones. With the "
        + "check mark voicemill speaks on it anyway."
    static let headphonesCoreTooOld = "The registered installation does not know \"Speak only "
        + "with headphones\" yet. Update it or switch the conversation mode to the app."
    static let marker = "Show the speech marker in apps"
    static let markerHelp = "Shows in apps such as T3 Code what voicemill reads aloud, as a line "
        + "with a speaker under the answer. In the terminal the marker stays as it is."
    static let markerWithoutHook = "The entry in Claude Code is missing for this. Open "
        + "Conversation mode > Set up, turn on \"Allow showing the speech marker in apps\" and "
        + "register again."
    static let markerCoreTooOld = "The registered installation does not know the speech marker "
        + "in apps yet. Update it or switch the conversation mode to the app."
    /// Stock of fixed announcements, submenu in Conversation mode
    static let stock = "Fixed announcements"
    static let stockOn = "Keep in stock"
    static let stockHelp = "Approvals, questions and aborts sound at once as soon as their "
        + "fixed part has been recorded once, instead of being computed anew every time."
    static let stockLast = "Re-record last"
    static let stockAll = "Re-record all"
    static let stockRedoTitle = "Re-record fixed announcements"
    static func stockDeleted(_ count: Int) -> String {
        switch count {
        case 0: return "There was no recording to delete."
        case 1: return "1 recording deleted. It will be recorded anew next time."
        default: return "\(count) recordings deleted. They will be recorded anew next time."
        }
    }
    static let stockCoreTooOld = "The registered installation does not know the stock of fixed "
        + "announcements yet. Update it or switch the conversation mode to the app."
    static let duck = "Lower other sounds"
    /// Next to the slider of the level and as tooltip
    static let duckLevel = "Other sounds"
    static let duckLevelHelp = "How loud other programs stay while voicemill speaks"
    static let duckCoreTooOld = "The registered installation does not know lowering other "
        + "sounds yet. Update it or switch the conversation mode to the app."
    /// Notice at the entry when the watch ends repeatedly or Core Audio does not answer or refuses
    /// the lowering
    static let duckDisturbed = "Lowering disturbed, see log"
    static let duckDisturbedHelp = "The watch ended several times, Core Audio does not answer "
        + "or refuses the lowering, or the shortcuts for SoundSource fail repeatedly. The log is in "
        + "~/Library/Logs/voicemill/duck.log; turning it off and on again restarts it."
    /// Notice at the entry while SoundSource runs and the watch does not duck through
    /// SoundSource: an older core that does not know the shortcuts, or live activities for
    /// Shortcuts are on (duck.py, soundsource_ducks)
    static let duckSoundSource = "Lower other sounds: resting, SoundSource runs"
    static let duckSoundSourceHelp = "SoundSource plays the sound of all programs itself, the "
        + "voice of voicemill too. Lowering then works through two shortcuts for "
        + "SoundSource, but only from macOS 27.3 and only if the switch for Shortcuts in "
        + "System Settings under Menu Bar > "
        + "Live Activities is off. Otherwise every call takes "
        + "memory that macOS does not free."
    /// While SoundSource runs: without the two shortcuts lowering rests, with them the watch
    /// turns the sliders of SoundSource down
    static let duckShortcutsMissing = "Lower other sounds: resting, shortcuts missing"
    static let duckShortcutsMissingHelp = "SoundSource plays the sound of all programs itself. "
        + "Lowering then goes through SoundSource, and for that voicemill needs two shortcuts. "
        + "The entry below sets them up."
    static let duckViaSoundSourceHelp = "SoundSource runs: while speaking, voicemill turns the "
        + "sliders of other programs in SoundSource down and back up afterwards."
    static let shortcutsSetUp = "Set up shortcuts for SoundSource"
    static let shortcutsRunning = "Setting up shortcuts for SoundSource …"
    static let shortcutsTitle = "Shortcuts for SoundSource"
    static let shortcutsImport = "Shortcuts is about to open two shortcuts for import. Click "
        + "\"Add Shortcut\" for both. Then voicemill calls them once; if Shortcuts asks whether "
        + "it may pass content to SoundSource, always allow it."
    static let checkTitle = "Check of the conversation mode"
    static let checkAllPresent = "All present."
    static func checkProblems(_ n: Int) -> String { "\(n) problem(s) found." }
    static let removeTitle = "Remove the conversation mode?"
    static let removeText = "voicemill takes its entries out of the settings of Claude Code. "
        + "Your other entries stay."
    static let removeNothing = "There is nothing to remove: the settings of Claude Code contain "
        + "no entry of this app."
    static let removed = "Removed. Claude no longer speaks."
    static let errorTitle = "That did not work"

    // Errors of the actions in the Shortcuts app; their titles are in Actions.swift
    static let actionCoreUnknown = "voicemill is not ready yet. Try again in a minute."
    static let actionCoreDoesNotStart = "voicemill could not start its core. Install the app again."
    static func actionCloneDoesNotStart(_ dir: String) -> String {
        "voicemill could not start the registered installation. Run setup.sh in \(dir)."
    }
    static let actionModelsMissing = "The speech models are still missing. Download them in "
        + "voicemill under Conversation mode > Set up."
    static let actionDurationLimits = "The duration must be between 1 minute and 24 hours."
    static let actionVolumeLimits = "The volume must be between 0 and 100 percent."

    // Selected text from another program; the entry in the Services menu is in Info.plist
    static let readingNot = "Reading aloud does not work right now"
    static let readingWithoutText = "The selection contains no text."
    static let readingCoreTooOld = "The clone is older than the app and does not know reading "
        + "aloud yet. Update it with git pull."

    static let aboutText = "Local English speech output for Claude Code, under the AGPL-3.0. "
        + "Audiobooks from texts and PDFs are made by the clone of the repo (narrate.sh)."
    static let sourceCode = "Source code"
    static let upToDate = "voicemill is up to date."
    static func newer(_ version: String) -> String { "voicemill \(version) is out." }
    static let newerBrew = "Update in the terminal with:"
    static let newerDownload = "The new version is on GitHub."
    static let toRelease = "To the release"
    static let updatesError = "GitHub does not answer. Try again later."

    // Setup
    static let windowTitle = "Set up voicemill"
    static let steps = ["Check Mac", "Models", "Listening test", "Conversation mode", "Done"]
    static let next = "Next"
    static let back = "Back"
    static let close = "Close"
    static let retry = "Try again"

    static let placeWrong = "voicemill runs from the disk image or from a translocation folder of "
        + "macOS. Drag the app into the Applications folder and start it from there."
    static let placeGood = "voicemill is in the Applications folder."
    static func space(_ free: Double) -> String {
        String(format: "%.1f GB free, the models need about 3 GB.", free)
    }
    static let spaceTooLittle = "Too little space. Free about 4 GB and check again."
    static let claudePresent = "Claude Code is set up."
    static let claudeMissing = "Claude Code is missing. voicemill reads its answers aloud; "
        + "without Claude Code there is nothing to speak."
    static let claudeGuide = "Install Claude Code"

    static let modelsPresent = "The speech models are already on this Mac."
    static let modelsMissing = "voicemill downloads about 3 GB of speech models from Hugging "
        + "Face once. After that it speaks without a network."
    static let modelsLoad = "Download"
    static let modelsAbort = "Cancel discards the file that is loading; finished ones stay."
    static func modelsProgress(_ loaded: Double, _ total: Double) -> String {
        String(format: "%.2f of %.2f GB", loaded, total)
    }

    static let sampleText = "Choose a voice and listen to it. The first sample takes a few "
        + "seconds longer because the model loads."
    static let sampleRunning = "Speaking …"
    static func voiceNotSaved(_ reason: String) -> String {
        "The voice was not saved: \(reason)"
    }

    static let consent = "voicemill reads Claude's answers aloud. For this it registers itself "
        + "in the settings of Claude Code. Your other entries stay."
    static let alwaysOn = "Every session speaks from the start"
    static let alwaysOnNotice = "Costs about 1,000 tokens per session (measured in Stimmwerk), also in sessions that work "
        + "in the background. Without it, /speak turns the mode on per session."
    static let announceWaiting = "Announcement when Claude asks or waits for an approval"
    static let display = "Allow showing the speech marker in apps"
    static let displayNotice = "For apps such as T3 Code; the switch for it is under "
        + "Conversation mode afterwards. With it Claude also speaks a short sentence before "
        + "longer work. In the terminal every line then waits briefly for voicemill, about 0.06 s."
    static let showChange = "Show change"
    static let register = "Register"
    static let otherInstallation = "Claude Code already speaks through another installation of "
        + "voicemill, say a clone of the repo. Both at once would speak every answer twice."
    static let keep = "Keep"
    static let switchToApp = "Switch to the app"
    static let keepText = "The app uses the registered installation for sample, mute, stop, "
        + "replay, history, voice and tempo."
    static let registered = "Registered."

    static let doneAlwaysOn = "Open Claude Code and ask a question. The first answer takes a "
        + "few seconds longer."
    static let doneSpeak = "Open Claude Code and turn the conversation mode on with /speak. "
        + "The first answer takes a few seconds longer."
}
