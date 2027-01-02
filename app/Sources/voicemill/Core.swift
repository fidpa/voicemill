// Core.swift - calls of the Python core: speak.sh, hook script and models.py
//
// The app has no logic of its own for hooks, settings or models; it calls the commands of the
// core with --json (plan, section 1). The core is the one in the bundle or a clone: if the hooks
// in settings.json point to a clone, the app calls that one for sample, mute, stop, replay,
// history, voice, tempo and the switches of the menu (let answers finish, microphone, speech
// marker), so that only one service with one state speaks (check --json, field hooks_core).
import Foundation

struct Core: Equatable, Sendable {
    let dir: URL
    let python: URL
    let inBundle: Bool

    static let bundle: Core = {
        let res = Bundle.main.resourceURL!
        return Core(dir: res.appendingPathComponent(Identity.core),
                    python: res.appendingPathComponent(Identity.pythonInBundle), inBundle: true)
    }()

    /// Core for a hook script from hooks_core (DIR/integrations/claude-code/SCRIPT); nil if no
    /// Python lies there that it can run with
    static func forScript(_ path: String) -> Core? {
        var dir = URL(fileURLWithPath: path)
        for _ in 0..<3 { dir.deleteLastPathComponent() }
        if dir.standardizedFileURL.path == bundle.dir.standardizedFileURL.path {
            return bundle
        }
        let python = dir.appendingPathComponent(Identity.pythonInClone)
        guard FileManager.default.isExecutableFile(atPath: python.path) else { return nil }
        return Core(dir: dir, python: python, inBundle: false)
    }

    var hookScript: URL { dir.appendingPathComponent(Identity.hookScript) }
    var modelsScript: URL { dir.appendingPathComponent(Identity.modelsScript) }
    var speakSh: URL { dir.appendingPathComponent(Identity.speakScript) }

    /// Voices of the core: one .wav each in voices/
    var voices: [String] {
        let files = (try? FileManager.default.contentsOfDirectory(
            atPath: dir.appendingPathComponent(Identity.voicesDir).path)) ?? []
        return files.filter { $0.hasSuffix(".wav") }.map { String($0.dropLast(4)) }.sorted()
    }

    /// Environment for the core: only what it needs. An app from the Finder gets no shell
    /// environment, and the PYTHONPATH or PYTHONHOME of a user do not belong in it
    static var environment: [String: String] {
        let own = ProcessInfo.processInfo.environment
        var env = ["PATH": Identity.path, "LANG": own["LANG"] ?? "en_US.UTF-8"]
        for name in ["HOME", "USER", "LOGNAME", "TMPDIR", "SSH_AUTH_SOCK", "CLAUDE_CONFIG_DIR",
                     "XDG_CONFIG_HOME", "HF_HOME", "VOICEMILL_VOICES"] {
            if let value = own[name] { env[name] = value }
        }
        return env
    }

    /// Python script of the core; in the bundle with -s -B like the hooks (no user site, no
    /// bytecode in the signed bundle)
    func process(_ script: URL, _ arguments: [String]) -> Process {
        let p = Process()
        p.executableURL = python
        p.arguments = (inBundle ? ["-s", "-B"] : []) + [script.path] + arguments
        p.environment = Core.environment
        p.currentDirectoryURL = dir
        return p
    }

    func speak(_ arguments: [String]) -> Process {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/bash")
        p.arguments = [speakSh.path] + arguments
        p.environment = Core.environment
        return p
    }
}

/// Result of a call: exit code, stdout, stderr and the last JSON line of stdout
struct Run {
    /// rc of a process that did not start; error is then the text of macOS
    static let notStarted: Int32 = -1

    let rc: Int32
    let out: String
    let error: String

    var json: [String: Any] {
        for line in out.split(separator: "\n").reversed() {
            if let data = line.data(using: .utf8),
               let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
                return object
            }
        }
        return [:]
    }

    /// One sentence for the user: message from the JSON, else the last line of stderr
    var message: String {
        if let text = json["error"] as? String, !text.isEmpty { return text }
        if let text = json["message"] as? String, !text.isEmpty { return text }
        return error.split(separator: "\n").last.map(String.init) ?? "Exit \(rc)"
    }
}

/// What check --json says about which installations the hooks in settings.json call
enum HookState: Equatable {
    /// Hook scripts; empty if nothing is registered
    case known([String])
    /// settings.json is not readable, or check failed, with the reason. That is something other
    /// than "nothing registered": what applied before keeps applying
    case unknown(String)

    init(_ run: Run) {
        let json = run.json
        if let hooks = json["hooks_core"] as? [String] {
            self = .known(hooks)
            return
        }
        let lines = json["lines"] as? [[String: Any]] ?? []
        let reason = lines.first {
            $0["area"] as? String == "Hooks" && $0["level"] as? String == "error"
        }?["text"] as? String
        self = .unknown(reason ?? run.message)
    }

    var reason: String? {
        if case .unknown(let reason) = self { return reason }
        return nil
    }

    /// Core that speaks: the one the hooks point to, else the one in the bundle; if it is
    /// unknown, the previous one stays
    func core(previous: Core) -> Core {
        guard case .known(let hooks) = self else { return previous }
        return hooks.count == 1 ? (Core.forScript(hooks[0]) ?? .bundle) : .bundle
    }

    /// Whether voice and tempo from the same answer apply. With an unreadable settings.json only
    /// those from the settings file are in there; they are better than the default, but not better
    /// than ones already read. Without lines nothing is in there, and a choice in the menu stays
    func settingsApply(_ json: [String: Any], read: Bool) -> Bool {
        reason == nil || !read && json["lines"] != nil
    }

    /// Whether the setup window opens by itself: the first time without registered hooks. If an
    /// action started the app, the user is not looking right now; then only when they open the
    /// app themselves
    func setupDue(shown: Bool, actionCalled: Bool, opened: Bool) -> Bool {
        self == .known([]) && !shown && (!actionCalled || opened)
    }
}

enum Call {
    /// Run a process in the background; done comes on the queue on, by default on the main thread.
    /// input goes to stdin, started comes right after the start
    static func start(_ p: Process, input: Data? = nil, on queue: DispatchQueue = .main,
                      started: @escaping () -> Void = {}, done: @escaping (Run) -> Void) {
        let out = Pipe(), err = Pipe()
        let into = input == nil ? nil : Pipe()
        p.standardOutput = out
        p.standardError = err
        p.standardInput = into ?? FileHandle.nullDevice
        DispatchQueue.global(qos: .userInitiated).async {
            do {
                try p.run()
            } catch {
                let run = Run(rc: Run.notStarted, out: "", error: "\(error)")
                queue.async { done(run) }
                return
            }
            started()
            if let into, let input {
                // Next to the reading, otherwise a long text and a full output would hold each
                // other up. If the core ends before that, the writing is to fail and not end the
                // app with SIGPIPE; its exit code says why it ended
                let handle = into.fileHandleForWriting
                _ = fcntl(handle.fileDescriptor, F_SETNOSIGPIPE, 1)
                DispatchQueue.global().async {
                    try? handle.write(contentsOf: input)
                    try? handle.close()
                }
            }
            // Read both pipes before waiting: a full pipe would stop the process
            var errData = Data()
            let group = DispatchGroup()
            group.enter()
            DispatchQueue.global().async {
                errData = err.fileHandleForReading.readDataToEndOfFile()
                group.leave()
            }
            let outData = out.fileHandleForReading.readDataToEndOfFile()
            group.wait()
            p.waitUntilExit()
            let run = Run(rc: p.terminationStatus,
                          out: String(decoding: outData, as: UTF8.self),
                          error: String(decoding: errData, as: UTF8.self))
            queue.async { done(run) }
        }
    }

    /// Process whose stdout writes JSON lines bit by bit (models.py load --json); line comes per
    /// line on the main thread, done at the end
    static func lines(_ p: Process, line: @escaping ([String: Any]) -> Void,
                      done: @escaping (Run) -> Void) {
        let out = Pipe(), err = Pipe()
        p.standardOutput = out
        p.standardError = err
        p.standardInput = FileHandle.nullDevice
        var rest = Data()
        out.fileHandleForReading.readabilityHandler = { handle in
            rest.append(handle.availableData)
            while let end = rest.firstIndex(of: UInt8(ascii: "\n")) {
                let data = rest[rest.startIndex..<end]
                rest.removeSubrange(rest.startIndex...end)
                if let object = try? JSONSerialization.jsonObject(with: Data(data))
                    as? [String: Any] {
                    DispatchQueue.main.async { line(object) }
                }
            }
        }
        p.terminationHandler = { proc in
            out.fileHandleForReading.readabilityHandler = nil
            let errData = err.fileHandleForReading.readDataToEndOfFile()
            let run = Run(rc: proc.terminationStatus, out: "",
                          error: String(decoding: errData, as: UTF8.self))
            DispatchQueue.main.async { done(run) }
        }
        do {
            try p.run()
        } catch {
            done(Run(rc: Run.notStarted, out: "", error: "\(error)"))
        }
    }
}
