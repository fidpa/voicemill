// Ducker.swift - other sounds quieter while voicemill speaks (process tap of Core Audio)
//
// When to duck, the watch in the core decides (tools/duck.py, started through
// claude_speak.py duck watch); it writes JSON lines to stdout. Here is only the sound: a tap
// over all programs except the exempted ones on the default output device, whose original sound
// is muted meanwhile (CATapMutedWhenTapped), and a private aggregate device that plays it back
// quieter on the same device. Real-time audio does not exist in the core and would not work
// reliably in Python; that is the justified exception from "no logic in Swift" (STIMMWERK.md,
// section Mac app). Measured on Stimmwerk in the spike of 2026-12-05.
//
// All calls to Core Audio run on a queue of their own, never on the main thread: the first time,
// AudioDeviceCreateIOProcID waits until the user grants the permission (13 s in the spike), and
// AudioDeviceStop hung when two taps tapped each other. When the app ends, the tap ends with it,
// and the sound plays directly again. While SoundSource runs, the app creates no tap (reason in
// duck.py): then the watch itself turns the sliders of SoundSource down through two shortcuts
// and back when it stops. Here only its lines arrive, for the menu (shortcuts present,
// disturbed) and the log.
import AudioToolbox
import CoreAudio
import Foundation

/// Level, shared with the real-time thread of Core Audio. Without a lock: a Float is written in
/// one go, and a block with the old value cannot be heard
final class DuckerLevel {
    var factor: Float = 1
    var target: Float = 1
    var step: Float = 0
}

/// Start of the running work on the queue, for the supervision on the main thread
private final class Begin {
    private let lock = NSLock()
    private var value: Date?
    var date: Date? {
        get { lock.lock(); defer { lock.unlock() }; return value }
        set { lock.lock(); value = newValue; lock.unlock() }
    }
}

final class Ducker {
    /// Tells the menu that disturbed, soundsource or shortcuts changed
    var changed: (() -> Void)?
    /// The watch reports that SoundSource runs; the app then creates no tap (duck.py), and a failed
    /// one no longer matters
    private(set) var soundsource = false {
        didSet {
            if soundsource { set(tapMissing: false) }
            if soundsource != oldValue { changed?() }
        }
    }
    /// Whether the two shortcuts for SoundSource are present; nil as long as the watch has not
    /// reported it, with an older core that does not know them, and as long as the ducking
    /// through SoundSource rests (line with null)
    private(set) var shortcuts: Bool? {
        didSet { if shortcuts != oldValue { changed?() } }
    }
    /// The watch ended several times, Core Audio does not answer or refuses the tap, or the
    /// shortcuts fail repeatedly; the menu shows a notice
    var disturbed: Bool { aborted || hung || shortcutsError || tapMissing }
    /// The watch reports shortcuts_error; it passes as soon as a call works again
    private var shortcutsError = false
    /// The watch could not be started or ended too often; until the next switching on
    private var aborted = false
    /// A call to Core Audio has been running for over a minute; it passes as soon as it returns.
    /// On the first ducking that is mostly the permission dialog, which waits for the user
    private var hung = false
    /// The last attempt to create the tap failed; it passes with the next one that works
    private var tapMissing = false

    private let queue = DispatchQueue(label: "voicemill.ducker")
    private let begin = Begin()
    private let logFile: Int32

    // Only on the queue
    private var tap = AudioObjectID(kAudioObjectUnknown)
    private var aggregate = AudioObjectID(kAudioObjectUnknown)
    private var proc: AudioDeviceIOProcID?
    private var description: CATapDescription?
    private var exempted: [AudioObjectID] = []
    private var pids: [pid_t] = []
    private var targetFactor: Float = 0.25
    private var rate: Float = 48000
    private let level = DuckerLevel()
    private var dissolve: DispatchWorkItem?
    /// Whether to duck. Without a tap that means: it failed, a new output device tries it once
    /// more. With a tap but without wanted it is just fading out
    private var wanted = false
    /// Switching on that the last job belongs to (session on the main thread)
    private var sessionOfSound = 0

    // Only on the main thread
    private var watch: Process?
    private var stopped = true
    private var attempts = 0
    private var watchSince = Date.distantPast
    private var lastAlive = Date.distantPast
    private var supervision: Timer?
    private var switchTimer: Timer?
    private var switchLast: Date?
    /// Counts on as soon as ducking stops; what Core Audio still reports after that about an old
    /// job no longer applies
    private var session = 0

    init() {
        let path = Identity.duckLog
        try? FileManager.default.createDirectory(at: path.deletingLastPathComponent(),
                                                 withIntermediateDirectories: true)
        // Larger than 1 MB: put it aside once, so that it does not grow without end
        if let size = try? FileManager.default.attributesOfItem(atPath: path.path)[.size]
            as? Int, size > 1_000_000 {
            let old = path.appendingPathExtension("1")
            try? FileManager.default.removeItem(at: old)
            try? FileManager.default.moveItem(at: path, to: old)
        }
        logFile = open(path.path, O_WRONLY | O_APPEND | O_CREAT, 0o644)
        onCoreAudio { self.observe() }
    }

    private func log(_ text: String) {
        guard logFile >= 0 else { return }
        let moment = ISO8601DateFormatter.string(from: Date(), timeZone: .current,
                                                 formatOptions: [.withInternetDateTime])
        let line = "\(moment) app: \(text)\n"
        _ = line.withCString { write(logFile, $0, strlen($0)) }
    }

    // MARK: Watch (main thread)

    /// Starts or stops the watch according to the switch; at the start of the app, after a
    /// click in the menu, when the menu opens and when the switch changes in the terminal. A watch
    /// given up after duckAttempts starts anew only after off and on again, as the notice in the
    /// menu says; otherwise it would vanish when the menu opens
    func reconcile() {
        let switchNow = ServiceState.duckSince()
        if switchNow != switchLast { set(aborted: false) }
        switchLast = switchNow
        switchWatch()
        if switchNow != nil {
            if watch == nil && stopped && !aborted {
                attempts = 0
                start()
            }
        } else {
            stop()
        }
    }

    /// Follows a change of the switch without an open menu. Only on a change, not on every
    /// look: otherwise a watch given up after duckAttempts would start anew every few seconds
    private func switchWatch() {
        guard switchTimer == nil else { return }
        let t = Timer(timeInterval: Identity.duckSwitchRound, repeats: true) { [weak self] _ in
            guard let self, ServiceState.duckSince() != self.switchLast else { return }
            self.reconcile()
        }
        RunLoop.main.add(t, forMode: .common)
        switchTimer = t
    }

    private func set(aborted: Bool? = nil, hung: Bool? = nil,
                     shortcutsError: Bool? = nil, tapMissing: Bool? = nil) {
        let before = disturbed
        if let aborted { self.aborted = aborted }
        if let hung { self.hung = hung }
        if let shortcutsError { self.shortcutsError = shortcutsError }
        if let tapMissing { self.tapMissing = tapMissing }
        if disturbed != before { changed?() }
    }

    /// What the watch reports about the path through SoundSource, back to unknown
    private func soundsourceForget() {
        soundsource = false
        shortcuts = nil
        set(shortcutsError: false)
    }

    private func start() {
        guard watch == nil else { return }
        stopped = false
        let core = Core.bundle
        let p = core.process(core.hookScript, ["duck", "watch"])
        let out = Pipe()
        p.standardOutput = out
        // stderr into the log: a pipe that nobody reads would stop the watch after 64 KB
        p.standardError = logFile >= 0
            ? FileHandle(fileDescriptor: logFile, closeOnDealloc: false)
            : FileHandle.nullDevice
        p.standardInput = FileHandle.nullDevice
        var rest = Data()
        out.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            if data.isEmpty {
                handle.readabilityHandler = nil
                return
            }
            rest.append(data)
            while let end = rest.firstIndex(of: UInt8(ascii: "\n")) {
                let line = Data(rest[rest.startIndex..<end])
                rest.removeSubrange(rest.startIndex...end)
                if let object = try? JSONSerialization.jsonObject(with: line) as? [String: Any] {
                    DispatchQueue.main.async { self?.line(object) }
                }
            }
        }
        p.terminationHandler = { [weak self] process in
            let rc = process.terminationStatus
            DispatchQueue.main.async { self?.watchEnded(process, rc) }
        }
        do {
            try p.run()
        } catch {
            onceMore("watch not startable: \(error)")
            return
        }
        watch = p
        lastAlive = Date()
        watchSince = lastAlive
        if supervision == nil {
            let t = Timer(timeInterval: 1, repeats: true) { [weak self] _ in self?.supervise() }
            RunLoop.main.add(t, forMode: .common)
            supervision = t
        }
    }

    /// Stops the watch and dissolves a tap; without a restart
    func stop() {
        stopped = true
        supervision?.invalidate()
        supervision = nil
        if let p = watch, p.isRunning { p.terminate() }
        watch = nil
        soundsourceForget()
        // If the call still hangs, the supervision reports it again after the next switching on
        set(hung: false)
        withoutSound()
    }

    /// Stop ducking and dissolve without a transition
    private func withoutSound() {
        session += 1
        set(tapMissing: false)
        onCoreAudio {
            self.wanted = false
            self.dissolveNow()
        }
    }

    /// For the end of the app: wait at most one second, after that the tap ends with the app
    func stopBeforeEnd() {
        stop()
        let done = DispatchSemaphore(value: 0)
        queue.async { done.signal() }
        _ = done.wait(timeout: .now() + 1)
    }

    private func line(_ object: [String: Any]) {
        lastAlive = Date()
        if let running = object["soundsource"] as? Bool { soundsource = running }
        if object["shortcuts"] is NSNull { shortcuts = nil }
        if let present = object["shortcuts"] as? Bool { shortcuts = present }
        if let error = object["shortcuts_error"] as? Bool {
            log(error ? "shortcuts for SoundSource fail repeatedly"
                : "shortcuts for SoundSource answer again")
            set(shortcutsError: error)
        }
        if let ducked = object["soundsource_ducks"] as? Bool {
            log(ducked ? "SoundSource ducked" : "SoundSource restored")
        }
        guard let on = object["duck"] as? Bool else { return }
        if on {
            let pids = (object["exempt"] as? [Int] ?? []).map { pid_t($0) }
            let factor = Float(object["factor"] as? Double ?? 0.25)
            let session = self.session
            onCoreAudio {
                self.sessionOfSound = session
                self.duck(pids, factor)
            }
        } else {
            onCoreAudio { self.rampUp() }
        }
    }

    private func watchEnded(_ process: Process, _ rc: Int32) {
        // A stopped predecessor may report only when a new one is already running
        guard watch === process || watch == nil else { return }
        watch = nil
        soundsourceForget()
        withoutSound()
        guard !stopped, ServiceState.duckOn() else {
            stopped = true
            return
        }
        if rc == Identity.duckAlreadyRunning {
            log("another watch is already running, no second one")
            stopped = true
            return
        }
        if Date().timeIntervalSince(watchSince) >= Identity.duckStable { attempts = 0 }
        onceMore("watch ended with \(rc)")
    }

    /// The watch does not run: start anew after a pause or give up after duckAttempts
    private func onceMore(_ reason: String) {
        attempts += 1
        log("\(reason), attempt \(attempts) of \(Identity.duckAttempts)")
        guard attempts < Identity.duckAttempts else {
            stopped = true
            set(aborted: true)
            return
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + Identity.duckRestart) {
            if !self.stopped && self.watch == nil && ServiceState.duckOn() { self.start() }
        }
    }

    /// Every second: without a sign of life from the watch, dissolve the tap. If a call to Core
    /// Audio hangs for longer than duckHangs, the ducking counts as disturbed until it returns
    private func supervise() {
        if Date().timeIntervalSince(lastAlive) > Identity.duckSilent {
            onCoreAudio {
                self.wanted = false
                self.dissolveNow()
            }
        }
        let long = begin.date.map {
            Date().timeIntervalSince($0) > Identity.duckHangs
        } ?? false
        if long && !hung {
            log("a call to Core Audio has been running for over a minute "
                + "(possibly waiting for the permission)")
        } else if !long && hung {
            log("Core Audio answers again")
        }
        set(hung: long)
    }

    // MARK: Core Audio (queue)

    private func onCoreAudio(_ work: @escaping () -> Void) {
        queue.async { self.measure(work) }
    }

    /// Around every work on the queue, also around the one that Core Audio or a timer starts
    /// there: otherwise the supervision does not see when it hangs
    private func measure(_ work: () -> Void) {
        begin.date = Date()
        work()
        begin.date = nil
    }

    private static let system = AudioObjectID(kAudioObjectSystemObject)

    private static func address(_ sel: AudioObjectPropertySelector) -> AudioObjectPropertyAddress {
        AudioObjectPropertyAddress(mSelector: sel, mScope: kAudioObjectPropertyScopeGlobal,
                                   mElement: kAudioObjectPropertyElementMain)
    }

    private static func defaultOutput() -> AudioDeviceID {
        var addr = address(kAudioHardwarePropertyDefaultOutputDevice)
        var id = AudioDeviceID(kAudioObjectUnknown)
        var size = UInt32(MemoryLayout<AudioDeviceID>.size)
        AudioObjectGetPropertyData(system, &addr, 0, nil, &size, &id)
        return id
    }

    private static func uid(_ device: AudioDeviceID) -> String? {
        var addr = address(kAudioDevicePropertyDeviceUID)
        var value: Unmanaged<CFString>?
        var size = UInt32(MemoryLayout<Unmanaged<CFString>?>.size)
        guard AudioObjectGetPropertyData(device, &addr, 0, nil, &size, &value) == 0,
              let v = value else { return nil }
        return v.takeRetainedValue() as String
    }

    /// Process objects for PIDs; a process not yet connected to Core Audio silently gives
    /// kAudioObjectUnknown and drops out (AudioHardware.h). If it joins later,
    /// exemptionsReconcile sets the exemptions anew
    private static func objects(_ pids: [pid_t]) -> [AudioObjectID] {
        pids.compactMap { pid in
            var addr = address(kAudioHardwarePropertyTranslatePIDToProcessObject)
            var p = pid
            var obj = AudioObjectID(kAudioObjectUnknown)
            var size = UInt32(MemoryLayout<AudioObjectID>.size)
            AudioObjectGetPropertyData(system, &addr, UInt32(MemoryLayout<pid_t>.size), &p,
                                       &size, &obj)
            return obj == AudioObjectID(kAudioObjectUnknown) ? nil : obj
        }
    }

    /// Observe output device and process list, once at the start
    private func observe() {
        var device = Ducker.address(kAudioHardwarePropertyDefaultOutputDevice)
        AudioObjectAddPropertyListenerBlock(Ducker.system, &device, queue) { [weak self] _, _ in
            guard let self else { return }
            self.measure { self.deviceChanged() }
        }
        var processes = Ducker.address(kAudioHardwarePropertyProcessObjectList)
        AudioObjectAddPropertyListenerBlock(Ducker.system, &processes, queue) { [weak self] _, _ in
            guard let self else { return }
            self.measure { self.exemptionsReconcile() }
        }
    }

    private var active: Bool { tap != AudioObjectID(kAudioObjectUnknown) }

    private func duck(_ newPids: [pid_t], _ factor: Float) {
        dissolve?.cancel()
        dissolve = nil
        pids = newPids
        targetFactor = factor
        wanted = true
        if !active {
            createAndReport()
            return
        }
        exemptionsReconcile()
        level.step = abs(level.factor - factor) / (rate * Identity.duckDown) + 1e-7
        level.target = factor
    }

    private func rampUp() {
        wanted = false
        guard active else { return }
        level.step = (1 - min(level.factor, 1)) / (rate * Identity.duckUp) + 1e-7
        level.target = 1
        let work = DispatchWorkItem { [weak self] in
            guard let self else { return }
            self.measure { self.dissolveNow() }
        }
        dissolve = work
        queue.asyncAfter(deadline: .now() + Double(Identity.duckUp) + 0.1,
                         execute: work)
    }

    private func createAndReport() {
        create()
        let missing = !active, session = sessionOfSound
        DispatchQueue.main.async {
            // By now it may be switched off or SoundSource started
            if session == self.session && !self.soundsource { self.set(tapMissing: missing) }
        }
    }

    private func create() {
        let output = Ducker.defaultOutput()
        guard let uid = Ducker.uid(output) else {
            log("no default output device")
            return
        }
        exempted = Ducker.objects(pids)
        let d = CATapDescription(__excludingProcesses: exempted.map { NSNumber(value: $0) },
                                 andDeviceUID: uid, withStream: 0)
        d.uuid = UUID()
        d.muteBehavior = .mutedWhenTapped
        d.isPrivate = true
        d.name = "voicemill"
        var st = AudioHardwareCreateProcessTap(d, &tap)
        guard st == 0 else {
            log("tap not created: \(st)")
            tap = AudioObjectID(kAudioObjectUnknown)
            return
        }
        description = d
        let agg: [String: Any] = [
            kAudioAggregateDeviceNameKey: "voicemill",
            kAudioAggregateDeviceUIDKey: UUID().uuidString,
            kAudioAggregateDeviceMainSubDeviceKey: uid,
            kAudioAggregateDeviceIsPrivateKey: true,
            kAudioAggregateDeviceIsStackedKey: false,
            kAudioAggregateDeviceTapAutoStartKey: true,
            kAudioAggregateDeviceSubDeviceListKey: [[kAudioSubDeviceUIDKey: uid]],
            kAudioAggregateDeviceTapListKey: [[kAudioSubTapDriftCompensationKey: true,
                                               kAudioSubTapUIDKey: d.uuid.uuidString]],
        ]
        st = AudioHardwareCreateAggregateDevice(agg as CFDictionary, &aggregate)
        guard st == 0 else {
            log("aggregate not created: \(st)")
            dissolveNow()
            return
        }
        var r = Float64(0)
        var addr = Ducker.address(kAudioDevicePropertyNominalSampleRate)
        var size = UInt32(MemoryLayout<Float64>.size)
        AudioObjectGetPropertyData(aggregate, &addr, 0, nil, &size, &r)
        rate = Float(r > 0 ? r : 48000)
        level.factor = 1
        level.target = targetFactor
        level.step = (1 - targetFactor) / (rate * Identity.duckDown) + 1e-7
        let l = level
        st = AudioDeviceCreateIOProcIDWithBlock(&proc, aggregate, nil) { _, input, _, out, _ in
            Ducker.mix(UnsafeMutableAudioBufferListPointer(UnsafeMutablePointer(mutating: input)),
                       UnsafeMutableAudioBufferListPointer(out), l)
        }
        guard st == 0 else {
            log("output not created: \(st)")
            dissolveNow()
            return
        }
        st = AudioDeviceStart(aggregate, proc)
        guard st == 0 else {
            log("output not started: \(st)")
            dissolveNow()
            return
        }
        log("ducks to \(targetFactor), \(Int(rate)) Hz, exempted \(pids)")
    }

    /// On the real-time thread: the last input buffer is the tap (Float, interleaved), output
    /// into the first output buffer, with the ramp to the target; further outputs stay silent
    private static func mix(_ input: UnsafeMutableAudioBufferListPointer,
                            _ output: UnsafeMutableAudioBufferListPointer,
                            _ level: DuckerLevel) {
        for b in output { if let z = b.mData { memset(z, 0, Int(b.mDataByteSize)) } }
        guard let source = input.last, let sd = source.mData,
              let target = output.first, let td = target.mData else { return }
        let sc = max(Int(source.mNumberChannels), 1)
        let tc = max(Int(target.mNumberChannels), 1)
        let n = min(Int(source.mDataByteSize) / 4 / sc, Int(target.mDataByteSize) / 4 / tc)
        let sp = sd.assumingMemoryBound(to: Float.self)
        let tp = td.assumingMemoryBound(to: Float.self)
        var f = level.factor
        let wanted = level.target
        let step = level.step
        for fr in 0..<n {
            if f > wanted { f = max(wanted, f - step) } else if f < wanted { f = min(wanted, f + step) }
            for k in 0..<tc { tp[fr * tc + k] = sp[fr * sc + min(k, sc - 1)] * f }
        }
        level.factor = f
    }

    /// Set the exemptions anew when an exempted process is connected to Core Audio only now
    /// (the player of LOCK_PY may open its output after the tap)
    private func exemptionsReconcile() {
        guard active, let d = description else { return }
        let new = Ducker.objects(pids)
        guard Set(new) != Set(exempted) else { return }
        d.processes = new
        var addr = Ducker.address(kAudioTapPropertyDescription)
        var ref: CATapDescription = d
        let st = withUnsafeMutablePointer(to: &ref) {
            AudioObjectSetPropertyData(tap, &addr, 0, nil,
                                       UInt32(MemoryLayout<CATapDescription>.size), $0)
        }
        if st != 0 { log("exemptions not set: \(st)") }
        exempted = new
    }

    /// New default output device: tap and aggregate belong to the old one, so create anew, unless it
    /// is just fading out. If the tap failed, it gets one more attempt with the new device
    private func deviceChanged() {
        guard active || wanted else { return }
        log("output device changed, \(wanted ? "creating anew" : "dissolving")")
        dissolveNow()
        if wanted { createAndReport() }
    }

    private func dissolveNow() {
        dissolve?.cancel()
        dissolve = nil
        if let p = proc, aggregate != AudioObjectID(kAudioObjectUnknown) {
            AudioDeviceStop(aggregate, p)
            AudioDeviceDestroyIOProcID(aggregate, p)
        }
        proc = nil
        if aggregate != AudioObjectID(kAudioObjectUnknown) {
            AudioHardwareDestroyAggregateDevice(aggregate)
        }
        aggregate = AudioObjectID(kAudioObjectUnknown)
        if tap != AudioObjectID(kAudioObjectUnknown) {
            AudioHardwareDestroyProcessTap(tap)
            log("dissolved")
        }
        tap = AudioObjectID(kAudioObjectUnknown)
        description = nil
        exempted = []
        level.factor = 1
        level.target = 1
    }
}
