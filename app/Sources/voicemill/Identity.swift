// Identity.swift - names, paths and values of the app in one place
//
// Together with Texts.swift and app/identity.sh, this is where names change between Stimmwerk and
// voicemill. Paths as in the core: socket and state file as in tools/speech_service.py, mute
// switch and voice as in integrations/claude-code/claude_speak.py.
import Foundation

enum Identity {
    /// Subdirectory of the core in Contents/Resources, like CORE in app/identity.sh
    static let core = "voicemill"
    /// Python in the bundle, next to the core (Contents/Resources/python)
    static let pythonInBundle = "python/bin/python3"
    /// Python of a clone
    static let pythonInClone = ".venv/bin/python"
    static let speakScript = "speak.sh"
    static let hookScript = "integrations/claude-code/claude_speak.py"
    static let modelsScript = "tools/models.py"
    static let voicesDir = "voices"

    /// Defaults of the stop hook (VOICE, TEMPO, LOUDER in claude_speak.py); the sample sounds
    /// like an answer. sampleTempo applies to the sample of the setup, to the sample in the menu
    /// as long as no valid tempo has been read, and marks the default in the menu Tempo
    static let defaultVoice = "colleague"
    static let sampleTempo = "1.0"
    static let sampleLouder = "8"

    /// Choice in the menu Tempo; the core takes 0.5 to 2.0 (TEMPO_RANGE). Written the way set
    /// writes them into the settings file
    static let tempoValues = ["0.85", "0.9", "0.95", "1.0", "1.05", "1.1", "1.15", "1.2", "1.25"]
    /// Area of the line with which check --json reports an invalid tempo
    static let tempoArea = "Tempo"
    /// Entries in the menu History; older ones are listed by history in the terminal
    static let historyInMenu = 25
    /// Choice in the menu "Mute for", in minutes; to key-mute the number goes with muteUnit
    /// ("30m"), as /speak mute 30m understands it (MUTE_MINUTES, MUTE_DURATION_LIMITS)
    static let muteMinutes = [5, 15, 30, 60, 120, 360]
    static let muteUnit = "m"
    /// Shortest and longest duration for key-mute in minutes (MUTE_DURATION_LIMITS in the hook
    /// script, there in seconds); the action "Mute voicemill" names them in its message
    static let muteMinuteLimits = 1...1440
    /// Actions for the Shortcuts app: beginning of the source of a job, by which an abort stops
    /// exactly that one, and for this many seconds speaking waits for the menu on a cold start
    /// (check asks sleeping devices one after another, up to 6 s each)
    static let actionSource = "shortcut-"
    static let actionCoreDeadline: TimeInterval = 60
    /// Selected text (ReadSelection.swift): option of speak.sh, beginning of the source and
    /// identifier of the notification when nothing sounds; a new one replaces the old one
    static let selectedOption = "--selected"
    static let selectedSource = "selected-"
    /// Addition in the output of speak.sh --selected when the first sound takes a while, and the
    /// sound that then confirms the click: of the system sounds the one with the slowest rise
    /// (143 ms) and the lowest pitch (236 Hz), 0.3 s short (measured on Stimmwerk on 2026-12-31),
    /// and quiet on top
    static let selectedLoading = "model loading"
    static let selectedSound = "Bottle"
    static let selectedSoundVolume: Float = 0.4
    static let selectedNotice = "read-selection"
    /// Field reason from speak.sh --pause --json when nothing sounds or waits
    static let pauseEmpty = "empty"
    /// Note in the history when an answer stayed silent because its project is muted
    /// (SILENT_PROJECT in the hook script)
    static let silentProject = "project"
    /// Note in the history and field silent in projects --json when a project is silent because
    /// of solo (SILENT_SOLO in the hook script)
    static let silentSolo = "solo"

    /// SF Symbols of the menu entries, all present since macOS 13 (minimum macOS is 15)
    static let symbolStatus = "waveform"
    /// Left and right of the volume slider, as in the Sound menu of macOS
    static let symbolQuiet = "speaker.fill"
    static let symbolLoud = "speaker.wave.3.fill"
    static let symbolMute = "speaker.slash"
    static let symbolMuteFor = "timer"
    static let symbolProjects = "folder.badge.minus"
    static let symbolLetFinish = "ellipsis.bubble"
    static let symbolMicrophone = "mic.slash"
    static let symbolHeadphones = "headphones"
    static let symbolMarker = "quote.bubble"
    static let symbolDuck = "music.note"
    static let symbolStock = "tray.full"
    static let symbolStockLast = "arrow.uturn.backward"
    static let symbolStockAll = "arrow.triangle.2.circlepath"
    static let symbolPause = "pause"
    static let symbolResume = "playpause"
    static let symbolStop = "stop"
    static let symbolReplay = "arrow.counterclockwise"
    static let symbolMissed = "text.badge.checkmark"
    static let symbolHistory = "clock.arrow.circlepath"
    static let symbolVoice = "person.wave.2"
    static let symbolTempo = "metronome"
    static let symbolSample = "play"
    static let symbolConversationMode = "bubble.left.and.bubble.right"
    static let symbolSetUp = "gearshape"
    static let symbolCheck = "checkmark.circle"
    static let symbolRemove = "trash"
    static let symbolQuitService = "power"
    static let symbolCoreAudio = "arrow.clockwise"
    static let symbolCoreAudioNotify = "bell"
    static let symbolHotkeys = "keyboard"
    static let symbolLogin = "person.crop.circle.badge.checkmark"
    static let symbolLog = "doc.text"
    static let symbolAbout = "info.circle"
    static let symbolUpdates = "arrow.down.circle"
    static let symbolQuit = "xmark.circle"

    private static let home = FileManager.default.homeDirectoryForCurrentUser
    /// Directory of socket and state file (DEFAULT_SOCKET in speech_service.py)
    static let serviceDir = home.appendingPathComponent("Library/Caches/voicemill")
    static let socketFile = "speech_service.sock"
    static let stateFile = "speech_service.state"
    /// Directory of the mute switch (player_lock in claude_speak.py)
    static let muteDir = home.appendingPathComponent(".cache/voicemill")
    static let muteFile = "mute"
    /// Solo list in the same directory (SOLO_PROJECTS in claude_speak.py)
    static let soloFile = "solo-projects"
    /// Volume of this device in percent, in the same directory (VOLUME in claude_speak.py)
    static let volumeFile = "volume"
    /// Switch "Let answers finish", in the same directory; if the file is there, it is off
    /// (LET_FINISH_OFF in claude_speak.py and speech_service.py)
    static let letFinishOffFile = "let-finish-off"
    /// Switch of the pause while the microphone is busy, in the same directory (MICROPHONE in
    /// claude_speak.py and speech_service.py)
    static let microphoneFile = "microphone"
    /// Switch "Speak only with headphones", in the same directory (HEADPHONES_ONLY in
    /// claude_speak.py and speech_service.py)
    static let headphonesOnlyFile = "headphones-only"
    /// Switch "Show the speech marker in apps", in the same directory (MARKER_SHOW in
    /// claude_speak.py)
    static let markerFile = "marker"
    /// Switch and level of the lowering of other sounds, in the same directory (DUCK, DUCK_LEVEL
    /// and DUCK_LEVEL_DEFAULT in claude_speak.py, SWITCH and LEVEL in tools/duck.py)
    static let duckFile = "duck"
    /// Switch of the stock of fixed announcements, in the same directory; while the file lies,
    /// it is off (STOCK_OFF in claude_speak.py and tools/stock.py)
    static let stockOffFile = "stock-off"
    static let duckLevelFile = "duck-level"
    static let duckLevelDefault = 50
    /// Log of the watch (stderr) and of the ducker, next to the one of the service
    static let duckLog = home.appendingPathComponent("Library/Logs/voicemill/duck.log")
    /// Without a sign of life from the watch for this long the ducker dissolves the tap (ALIVE
    /// in duck.py is 1 s); it restarts after duckRestart, at most duckAttempts times in a row,
    /// where a run from duckStable on forgets the old crashes; RC_ALREADY_RUNNING in duck.py
    /// means: another watch runs
    static let duckSilent: TimeInterval = 3
    static let duckRestart: TimeInterval = 5
    static let duckAttempts = 3
    static let duckStable: TimeInterval = 60
    static let duckAlreadyRunning: Int32 = 3
    /// If work on Core Audio runs longer, the ducking counts as disturbed. Not earlier, because the
    /// first call waits for the permission dialog (on 2026-12-05 once 13 s, once over a minute,
    /// until the user clicked, measured on Stimmwerk)
    static let duckHangs: TimeInterval = 60
    /// This often the ducker looks at the switch, which may also change in the terminal
    static let duckSwitchRound: TimeInterval = 2
    /// Ramp of the level down and up, in seconds
    static let duckDown: Float = 0.3
    static let duckUp: Float = 0.6
    static let log = home.appendingPathComponent("Library/Logs/voicemill/speech_service.log")
    static let claudeDir = home.appendingPathComponent(".claude")
    /// Where the command claude usually lies
    static let claudePlaces = [home.appendingPathComponent(".local/bin/claude").path,
                               "/opt/homebrew/bin/claude", "/usr/local/bin/claude"]

    /// Asks the app to quit 30 s after the last action from the Shortcuts app if an action started
    /// it (Quitting.swift)
    static let actionsService = "/usr/libexec/linkd"

    /// PATH for the core: without Homebrew, what the core needs it has in the bundle. /usr/sbin
    /// for ioreg (idle time); speak.sh appends /opt/homebrew/bin itself, for the tempo
    static let path = "/usr/bin:/bin:/usr/sbin:/sbin"

    /// Space for the models with headroom (models about 3 GB, load leaves 500 MB free)
    static let spaceNeeded: Int64 = 4_000_000_000

    static let repo = "https://github.com/fidpa/voicemill"
    static let latestRelease = "https://api.github.com/repos/fidpa/voicemill/releases/latest"
    static let claudeCodeGuide = "https://code.claude.com/docs/en/overview"
    static let brewUpgrade = "brew upgrade --cask voicemill"
    static let caskDir = "/opt/homebrew/Caskroom/voicemill"

    /// UserDefaults: setup offered once
    static let setupShown = "setupShown"
    /// UserDefaults: duration in minutes for which a click in the menu "Projects" mutes; without
    /// a choice projectDurationDefault (as PROJECT_MUTE_DEFAULT in the hook script)
    static let projectDuration = "projectDuration"
    static let projectDurationDefault = 60
    /// UserDefaults: notification about a hanging Core Audio on, and whether this hang has been
    /// notified
    static let coreAudioNotify = "coreAudioNotify"
    static let coreAudioNotified = "coreAudioNotified"
    /// UserDefaults: switch of the keyboard shortcuts (off by default) and their assignment per
    /// command; without an assignment the suggestions apply (HotkeyCommand.suggestion)
    static let hotkeysOn = "hotkeysOn"
    static let hotkeysAssignment = "hotkeysAssignment"
    /// Four characters by which the app recognizes its keyboard shortcuts at macOS ("VCML")
    static let hotkeysSignature: UInt32 = 0x5643_4D4C
    /// Identifier of the notification; a new one replaces the old one
    static let coreAudioNotificationID = "core-audio"
    /// Right edge of the column in the menu "Projects" (until when muted, when last spoken)
    static let projectColumn: CGFloat = 230
}
