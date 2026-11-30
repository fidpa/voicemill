// ServiceState.swift - state of the service and of the mute switch, without asking in a loop
//
// The service writes speech_service.state next to its socket (docstring of
// tools/speech_service.py), the mute switch is the file mute under ~/.cache/voicemill. The app
// watches both directories with a DispatchSource; a change replaces the file via rename, and the
// directory reports that. The detailed status it fetches only when the menu opens.
import Darwin
import Foundation

enum Phase {
    case off, loading, ready, speaking, error
}

final class ServiceState {
    private(set) var phase = Phase.off
    private(set) var mute = false
    var changed: (() -> Void)?
    private var sources: [DispatchSourceFileSystemObject] = []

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
        read()
    }

    /// Read the files; a state file whose process no longer lives (crash) means off
    func read() {
        var new = Phase.off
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
        }
        let newMute = FileManager.default.fileExists(
            atPath: Identity.muteDir.appendingPathComponent(Identity.muteFile).path)
        if new != phase || newMute != mute {
            phase = new
            mute = newMute
            changed?()
        }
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
