// ServiceState.swift - state of the service and of the mute switch, without asking in a loop
//
// The service writes speech_service.state next to its socket (docstring of
// tools/speech_service.py), the mute switch is the file mute under ~/.cache/voicemill. The app
// watches both directories with a DispatchSource; a change replaces the file via rename, and the
// directory reports that. The detailed status it fetches only when the menu opens.
// The second line of mute is a deadline (/speak mute 30m). Nobody deletes the file on time,
// therefore the app reads it anew once at the deadline, with a timer on the wall clock that
// survives sleep too, and after waking up. That is not a loop. The rules are those of
// mute_read in the hook script; the app only evaluates the number against the clock.
// Likewise solo-projects in the same directory, for the symbol: solo applies until the latest
// deadline of the lines (solo_read in the hook script). An exception to "no logic in Swift" like
// the deadline of mute: a call of the core on every change in the directory would cost a start
// of Python.
import AppKit
import Darwin
import Foundation

enum Phase {
    case off, loading, ready, speaking, error
}

final class ServiceState {
    private(set) var phase = Phase.off
    /// The service reports the audio output as failing (output_failing in the state file)
    private(set) var failing = false
    /// Whether coreaudiod hangs (hung under core_audio in the state file); nil: unknown, no
    /// service or one that does not know the field
    private(set) var coreAudioHung: Bool?
    /// Pause by hand (pause in the state file); the one for a busy microphone does not count
    private(set) var paused = false
    /// Speak only with headphones applies and none are there (headphones_missing); without a
    /// service no
    private(set) var headphonesMissing = false
    private(set) var mute = false
    /// End of the deadline of the mute switch; nil without a deadline or when not muted
    private(set) var muteUntil: Date?
    /// End of solo; nil if no solo applies
    private(set) var soloUntil: Date?
    var changed: (() -> Void)?
    private var sources: [DispatchSourceFileSystemObject] = []
    private var deadlineTimer: DispatchSourceTimer?

    func watch() {
        for dir in [Identity.serviceDir, Identity.muteDir] {
            try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
            let fd = open(dir.path, O_EVTONLY)
            guard fd >= 0 else { continue }
            let source = DispatchSource.makeFileSystemObjectSource(
                fileDescriptor: fd, eventMask: [.write, .rename, .delete], queue: .main)
            source.setEventHandler { [weak self] in self?.read() }
            source.setCancelHandler { close(fd) }
            source.resume()
            sources.append(source)
        }
        NSWorkspace.shared.notificationCenter.addObserver(
            forName: NSWorkspace.didWakeNotification, object: nil, queue: .main
        ) { [weak self] _ in self?.read() }
        read()
    }

    /// Read the files; a state file whose process no longer lives (crash) means off
    func read() {
        var new = Phase.off
        var newFailing = false
        var newPaused = false
        var newNoHeadphones = false
        var newCoreAudio: Bool?
        let file = Identity.serviceDir.appendingPathComponent(Identity.stateFile)
        if let data = try? Data(contentsOf: file),
           let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
           let pid = object["pid"] as? Int32, kill(pid, 0) == 0 || errno == EPERM {
            switch object["state"] as? String {
            case "loading": new = .loading
            case "ready": new = .ready
            case "speaking": new = .speaking
            case "error": new = .error
            default: new = .off
            }
            newFailing = object["output_failing"] is [String: Any]
            newPaused = object["pause"] is [String: Any]
            newNoHeadphones = object["headphones_missing"] as? Bool == true
            newCoreAudio = (object["core_audio"] as? [String: Any])?["hung"] as? Bool
        }
        let (newMute, newUntil) = ServiceState.muteRead()
        let newSolo = ServiceState.soloRead()
        deadlineSet([newUntil, newSolo].compactMap { $0 }.min())
        if new != phase || newFailing != failing || newPaused != paused
            || newNoHeadphones != headphonesMissing
            || newCoreAudio != coreAudioHung || newMute != mute || newUntil != muteUntil || newSolo != soloUntil {
            phase = new
            failing = newFailing
            paused = newPaused
            headphonesMissing = newNoHeadphones
            coreAudioHung = newCoreAudio
            mute = newMute
            muteUntil = newUntil
            soloUntil = newSolo
            changed?()
        }
    }

    /// End of solo as solo_read in the hook script: the latest deadline of the lines
    /// DEADLINE<TAB>NAME; without a file, unreadable, without a valid line or over nil
    static func soloRead(now: Date = Date()) -> Date? {
        let path = Identity.muteDir.appendingPathComponent(Identity.soloFile).path
        guard let data = FileManager.default.contents(atPath: path),
              let text = String(data: data, encoding: .utf8) else { return nil }
        let deadlines = text.split(separator: "\n").compactMap { line -> Double? in
            let parts = line.split(separator: "\t", maxSplits: 1)
            guard parts.count == 2, !parts[0].isEmpty,
                  parts[0].allSatisfy({ $0 >= "0" && $0 <= "9" }),
                  !parts[1].trimmingCharacters(in: .whitespaces).isEmpty else { return nil }
            return Double(parts[0])
        }
        guard let latest = deadlines.max() else { return nil }
        let until = Date(timeIntervalSince1970: latest)
        return until > now ? until : nil
    }

    /// Mute switch as mute_read in the hook script: without a file unmuted; the second line is
    /// the deadline in seconds since 1970, digits only. Over means unmuted. Without a deadline,
    /// with a line that is not a number, or unreadable means muted without a deadline
    static func muteRead(now: Date = Date()) -> (mute: Bool, until: Date?) {
        let path = Identity.muteDir.appendingPathComponent(Identity.muteFile).path
        guard FileManager.default.fileExists(atPath: path) else { return (false, nil) }
        guard let data = FileManager.default.contents(atPath: path),
              let text = String(data: data, encoding: .utf8) else { return (true, nil) }
        let lines = text.split(separator: "\n", omittingEmptySubsequences: false)
        let line = lines.count > 1
            ? lines[1].trimmingCharacters(in: .whitespacesAndNewlines) : ""
        guard !line.isEmpty, line.allSatisfy({ $0 >= "0" && $0 <= "9" }),
              let seconds = Double(line) else { return (true, nil) }
        let until = Date(timeIntervalSince1970: seconds)
        return until > now ? (true, until) : (false, nil)
    }

    /// Volume in percent as volume_read in the hook script: without a file, unreadable or
    /// without a number in the first line 100, above 100 counts as 100. Read when the menu
    /// opens; it is only written through the core
    static func volumeRead() -> Int {
        let path = Identity.muteDir.appendingPathComponent(Identity.volumeFile).path
        guard let data = FileManager.default.contents(atPath: path),
              let text = String(data: data, encoding: .utf8) else { return 100 }
        let line = text.split(separator: "\n", maxSplits: 1, omittingEmptySubsequences: false)
            .first.map { $0.trimmingCharacters(in: .whitespacesAndNewlines) } ?? ""
        guard !line.isEmpty, line.allSatisfy({ $0 >= "0" && $0 <= "9" }) else { return 100 }
        // Too large for Int means nil, so 100 as well
        return min(Int(line) ?? 100, 100)
    }

    /// Let answers finish is on: the file is not there (let_finish_on in the hook script)
    static func letFinishOn() -> Bool {
        !FileManager.default.fileExists(
            atPath: Identity.muteDir.appendingPathComponent(Identity.letFinishOffFile).path)
    }

    /// Pause while the microphone is busy is on: the file lies there (microphone_on in the hook
    /// script)
    static func microphoneOn() -> Bool {
        FileManager.default.fileExists(
            atPath: Identity.muteDir.appendingPathComponent(Identity.microphoneFile).path)
    }

    /// Speak only with headphones on: the file is there (headphones_only_on in the hook script)
    static func headphonesOnlyOn() -> Bool {
        FileManager.default.fileExists(
            atPath: Identity.muteDir.appendingPathComponent(Identity.headphonesOnlyFile).path)
    }

    /// Show the speech marker in apps on: the file is there (marker_show_on in the hook script)
    static func markerOn() -> Bool {
        FileManager.default.fileExists(
            atPath: Identity.muteDir.appendingPathComponent(Identity.markerFile).path)
    }

    /// Lower other sounds on: the file is there (duck_on in the hook script)
    static func stockOn() -> Bool {
        !FileManager.default.fileExists(
            atPath: Identity.muteDir.appendingPathComponent(Identity.stockOffFile).path)
    }

    static func duckOn() -> Bool {
        FileManager.default.fileExists(
            atPath: Identity.muteDir.appendingPathComponent(Identity.duckFile).path)
    }

    /// When the switch was last written; nil if it is off. This way an off and on between two looks
    /// is noticed too
    static func duckSince() -> Date? {
        let path = Identity.muteDir.appendingPathComponent(Identity.duckFile).path
        return (try? FileManager.default.attributesOfItem(atPath: path))?[.modificationDate] as? Date
    }

    /// Level in percent as duck_level_read in the hook script: without a file or without a
    /// number in the first line Identity.duckLevelDefault, above 100 counts as 100
    static func duckLevelRead() -> Int {
        let path = Identity.muteDir.appendingPathComponent(Identity.duckLevelFile).path
        guard let data = FileManager.default.contents(atPath: path),
              let text = String(data: data, encoding: .utf8) else { return Identity.duckLevelDefault }
        let line = text.split(separator: "\n", maxSplits: 1, omittingEmptySubsequences: false)
            .first.map { $0.trimmingCharacters(in: .whitespacesAndNewlines) } ?? ""
        guard !line.isEmpty, line.allSatisfy({ $0 >= "0" && $0 <= "9" }) else {
            return Identity.duckLevelDefault
        }
        return min(Int(line) ?? 100, 100)
    }

    /// Read anew once at the deadline, not switch to unmuted itself: a hook before v0.8.0 may
    /// have overwritten the file in place in the meantime, and the directory does not report
    /// that. The wall clock keeps running in sleep; one second extra, so that the deadline is
    /// surely over when read checks it
    private func deadlineSet(_ until: Date?) {
        deadlineTimer?.cancel()
        deadlineTimer = nil
        guard let until else { return }
        let timer = DispatchSource.makeTimerSource(queue: .main)
        timer.schedule(wallDeadline: .now() + max(0, until.timeIntervalSinceNow) + 1)
        timer.setEventHandler { [weak self] in self?.read() }
        timer.resume()
        deadlineTimer = timer
    }

    /// Status of the service via the socket (one JSON line there, one back), with a short
    /// deadline; nil if none runs
    static func status(done: @escaping ([String: Any]?) -> Void) {
        DispatchQueue.global(qos: .userInitiated).async {
            let reply = request(#"{"cmd": "status"}"#)
            DispatchQueue.main.async { done(reply) }
        }
    }

    private static func request(_ line: String) -> [String: Any]? {
        let path = Identity.serviceDir.appendingPathComponent(Identity.socketFile).path
        let fd = socket(AF_UNIX, SOCK_STREAM, 0)
        guard fd >= 0 else { return nil }
        defer { close(fd) }
        // If the service closes before the writing, it is to fail and not end the app with SIGPIPE
        var on: Int32 = 1
        setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &on, socklen_t(MemoryLayout<Int32>.size))
        var deadline = timeval(tv_sec: 2, tv_usec: 0)
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &deadline, socklen_t(MemoryLayout<timeval>.size))
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &deadline, socklen_t(MemoryLayout<timeval>.size))
        var address = sockaddr_un()
        address.sun_family = sa_family_t(AF_UNIX)
        let bytes = Array(path.utf8)
        guard bytes.count < MemoryLayout.size(ofValue: address.sun_path) else { return nil }
        withUnsafeMutableBytes(of: &address.sun_path) { target in
            for (i, b) in bytes.enumerated() { target[i] = b }
        }
        let connected = withUnsafePointer(to: &address) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                connect(fd, $0, socklen_t(MemoryLayout<sockaddr_un>.size))
            }
        }
        guard connected == 0 else { return nil }
        let outgoing = Array((line + "\n").utf8)
        guard write(fd, outgoing, outgoing.count) == outgoing.count else { return nil }
        var data = Data()
        var buffer = [UInt8](repeating: 0, count: 4096)
        while !data.contains(UInt8(ascii: "\n")) {
            let n = Darwin.read(fd, &buffer, buffer.count)  // the method read() would shadow it
            if n <= 0 { break }
            data.append(contentsOf: buffer[0..<n])
        }
        return (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
    }
}
