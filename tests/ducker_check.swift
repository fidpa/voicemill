// ducker_check.swift - checks for app/Sources/voicemill/Ducker.swift with a rebuilt Core Audio
//
// Compiled and started by tests/test_app_errors.py, in the same program as
// app_errors_check.swift, with the argument "ducker". The functions below are named like those of
// Core Audio and shadow them in the whole program: no run creates a tap or changes a device. The
// watch is the fake core. How that sounds on real audio only a listening test shows.
import CoreAudio
import Foundation

/// State of the fake. The ducker calls it on its queue, the checks read on the main thread
final class Sound: @unchecked Sendable {
    static let there = Sound()
    private let lock = NSLock()
    private var tapErrorValue: OSStatus = 0, tapThereValue = false, createdValue = 0
    private var listeners: [AudioObjectPropertySelector: () -> Void] = [:]
    /// Hold the call until someone calls signal
    private var stop: DispatchSemaphore?, create: DispatchSemaphore?
    private var creatingValue = false
    /// A call is in tapCreate right now
    var creating: Bool { lock.withLock { creatingValue } }

    var tapError: OSStatus {
        get { lock.withLock { tapErrorValue } }
        set { lock.withLock { tapErrorValue = newValue } }
    }
    var tapThere: Bool { lock.withLock { tapThereValue } }
    var created: Int { lock.withLock { createdValue } }

    func reset() {
        lock.withLock { tapErrorValue = 0; tapThereValue = false; createdValue = 0; stop = nil; create = nil }
    }
    func stopHolds() -> DispatchSemaphore {
        let s = DispatchSemaphore(value: 0)
        lock.withLock { stop = s }
        return s
    }
    func createHolds() -> DispatchSemaphore {
        let s = DispatchSemaphore(value: 0)
        lock.withLock { create = s }
        return s
    }
    func deviceChanges() { lock.withLock { listeners[kAudioHardwarePropertyDefaultOutputDevice] }?() }

    fileprivate func listen(_ sel: AudioObjectPropertySelector, _ block: @escaping () -> Void) {
        lock.withLock { listeners[sel] = block }
    }
    fileprivate func tapCreate() -> OSStatus {
        lock.withLock { () -> DispatchSemaphore? in creatingValue = true; return create }?.wait()
        return lock.withLock {
            creatingValue = false
            guard tapErrorValue == 0 else { return tapErrorValue }
            tapThereValue = true
            createdValue += 1
            return 0
        }
    }
    fileprivate func tapDissolve() { lock.withLock { tapThereValue = false } }
    fileprivate func stopping() {
        let s = lock.withLock { () -> DispatchSemaphore? in defer { stop = nil }; return stop }
        s?.wait()
    }
}

@discardableResult
func AudioObjectGetPropertyData(_ id: AudioObjectID, _ adr: UnsafePointer<AudioObjectPropertyAddress>,
                                _ q: UInt32, _ qd: UnsafeRawPointer?, _ g: UnsafeMutablePointer<UInt32>,
                                _ out: UnsafeMutableRawPointer) -> OSStatus {
    switch adr.pointee.mSelector {
    case kAudioHardwarePropertyDefaultOutputDevice: out.storeBytes(of: 42, as: UInt32.self)
    case kAudioDevicePropertyDeviceUID:
        out.assumingMemoryBound(to: Unmanaged<CFString>?.self).pointee = .passRetained("fake" as CFString)
    case kAudioHardwarePropertyTranslatePIDToProcessObject: out.storeBytes(of: 1001, as: UInt32.self)
    case kAudioDevicePropertyNominalSampleRate: out.storeBytes(of: 48000, as: Float64.self)
    default: return -1
    }
    return 0
}
@discardableResult
func AudioObjectSetPropertyData(_ id: AudioObjectID, _ adr: UnsafePointer<AudioObjectPropertyAddress>,
                                _ q: UInt32, _ qd: UnsafeRawPointer?, _ g: UInt32,
                                _ d: UnsafeRawPointer) -> OSStatus { 0 }
@discardableResult
func AudioObjectAddPropertyListenerBlock(_ id: AudioObjectID,
                                         _ adr: UnsafePointer<AudioObjectPropertyAddress>,
                                         _ q: DispatchQueue?,
                                         _ b: @escaping AudioObjectPropertyListenerBlock) -> OSStatus {
    let sel = adr.pointee.mSelector
    Sound.there.listen(sel) {
        q!.async {
            var a = AudioObjectPropertyAddress(mSelector: sel, mScope: 0, mElement: 0)
            b(1, &a)
        }
    }
    return 0
}
func AudioHardwareCreateProcessTap(_ d: CATapDescription!, _ t: UnsafeMutablePointer<AudioObjectID>!) -> OSStatus {
    let status = Sound.there.tapCreate()
    if status == 0 { t.pointee = 7 }
    return status
}
@discardableResult
func AudioHardwareDestroyProcessTap(_ t: AudioObjectID) -> OSStatus { Sound.there.tapDissolve(); return 0 }
func AudioHardwareCreateAggregateDevice(_ d: CFDictionary, _ a: UnsafeMutablePointer<AudioObjectID>) -> OSStatus {
    a.pointee = 8
    return 0
}
@discardableResult
func AudioHardwareDestroyAggregateDevice(_ a: AudioObjectID) -> OSStatus { 0 }
func AudioDeviceCreateIOProcIDWithBlock(_ p: UnsafeMutablePointer<AudioDeviceIOProcID?>, _ d: AudioObjectID,
                                        _ q: DispatchQueue?, _ b: @escaping AudioDeviceIOBlock) -> OSStatus {
    p.pointee = { _, _, _, _, _, _, _ in 0 }
    return 0
}
func AudioDeviceStart(_ d: AudioObjectID, _ p: AudioDeviceIOProcID?) -> OSStatus { 0 }
@discardableResult
func AudioDeviceStop(_ d: AudioObjectID, _ p: AudioDeviceIOProcID?) -> OSStatus { Sound.there.stopping(); return 0 }
@discardableResult
func AudioDeviceDestroyIOProcID(_ d: AudioObjectID, _ p: @escaping AudioDeviceIOProcID) -> OSStatus { 0 }

extension Check {
    // MARK: Fake watch

    static let switchFile = Identity.muteDir.appendingPathComponent(Identity.duckFile)
    static let on = #"echo '{"duck": true, "exempt": [1], "factor": 0.25}'"#
    static let off = #"echo '{"duck": false}'"#
    /// Lives until the check calls go(n)
    static func until(_ n: Int) -> String {
        #"until [ -e "$HOME/go\#(n)" ]; do echo '{"alive": true}'; sleep 0.05; done"#
    }
    static func go(_ n: Int) {
        FileManager.default.createFile(atPath: home.appendingPathComponent("go\(n)").path, contents: nil)
    }

    /// A ducker with the switch turned on and a watch after a script; stopped at the end
    static func ducker(_ script: [String], _ check: (Ducker) -> Void) {
        for n in 1...3 { try? FileManager.default.removeItem(at: home.appendingPathComponent("go\(n)")) }
        Sound.there.reset()
        behavior(script.joined(separator: "\n"))
        try! Data().write(to: switchFile)
        let d = Ducker()
        d.reconcile()
        check(d)
        try? FileManager.default.removeItem(at: switchFile)
        d.reconcile()
        // Also waits until the work of this ducker is over; otherwise it would count in the next case
        d.stopBeforeEnd()
        equal(wait { !Sound.there.tapThere }, true, "no tap at the end")
        equal(d.disturbed, false, "switched off nothing is disturbed")
    }

    static func duckerCheck() {
        try! FileManager.default.createDirectory(at: Identity.muteDir, withIntermediateDirectories: true)

        ducker([on, until(1), off, until(2)]) { d in
            equal(wait { Sound.there.tapThere }, true, "ducks")
            go(1)
            equal(wait { !Sound.there.tapThere }, true, "dissolves after fading out")
            equal(d.disturbed, false, "without a disturbance")
        }

        // Core Audio hangs while dissolving after the fading out, that is in the work of a timer
        ducker([on, until(1), off, until(2)]) { d in
            wait { Sound.there.tapThere }
            let holds = Sound.there.stopHolds()
            go(1)
            equal(wait(5) { d.disturbed }, true, "hang while dissolving is disturbed")
            holds.signal()
            equal(wait(5) { !d.disturbed }, true, "after that no longer")
        }
        // Likewise on a change of the device, which Core Audio reports itself
        ducker([on, until(1)]) { d in
            wait { Sound.there.tapThere }
            let holds = Sound.there.stopHolds()
            Sound.there.deviceChanges()
            equal(wait(5) { d.disturbed }, true, "hang on a change of the device is disturbed")
            holds.signal()
            equal(wait(5) { !d.disturbed }, true, "after that no longer")
        }
        ducker([on, until(1)]) { d in
            wait { Sound.there.tapThere }
            let holds = Sound.there.stopHolds()
            Sound.there.deviceChanges()
            wait(5) { d.disturbed }
            try? FileManager.default.removeItem(at: switchFile)
            d.reconcile()
            equal(d.disturbed, false, "switched off a hang no longer counts")
            holds.signal()
        }

        ducker([on, until(1), off, #"touch "$HOME/go3""#, until(2)]) { d in
            wait { Sound.there.tapThere }
            Sound.there.deviceChanges()
            equal(wait { Sound.there.created == 2 && Sound.there.tapThere }, true, "new device, new tap")
            go(1)
            // Only when the line for fading out is there; that then takes another 0.7 s
            let said = home.appendingPathComponent("go3").path
            wait { FileManager.default.fileExists(atPath: said) }
            wait(0.15) { false }
            Sound.there.deviceChanges()
            equal(wait { !Sound.there.tapThere }, true, "change while fading out dissolves")
            wait(0.8) { false }
            equal([Sound.there.created, Sound.there.tapThere ? 1 : 0], [2, 0], "and does not create anew")
        }

        tapFails()
        watchEnds()
    }

    static func tapFails() {
        ducker([until(1), on, until(2), off, until(3)]) { d in
            Sound.there.tapError = -50
            go(1)
            equal(wait { d.disturbed }, true, "failed tap is disturbed")
            Sound.there.tapError = 0
            Sound.there.deviceChanges()
            equal(wait { Sound.there.tapThere }, true, "a new device tries it once more")
            equal(wait { !d.disturbed }, true, "worked: no longer disturbed")
            go(2)
            wait { !Sound.there.tapThere }
            Sound.there.deviceChanges()
            wait(0.3) { false }
            equal(Sound.there.created, 1, "without speaking a new device creates nothing")
        }
        ducker([until(1), on, until(2),
                #"echo '{"soundsource": true}'"#, off, until(3)]) { d in
            Sound.there.tapError = -50
            go(1)
            wait { d.disturbed }
            go(2)
            equal(wait { d.soundsource }, true, "SoundSource starts")
            equal(d.disturbed, false, "the failed tap then no longer matters")
        }
        // The error arrives only when it is already switched off
        ducker([until(1), on, until(2)]) { d in
            Sound.there.tapError = -50
            let create = Sound.there.createHolds()
            go(1)
            equal(wait { Sound.there.creating }, true, "is creating right now")
            try? FileManager.default.removeItem(at: switchFile)
            d.reconcile()
            // Not either if it is switched on again by now but nothing sounds yet
            try? FileManager.default.removeItem(at: home.appendingPathComponent("go1"))
            try! Data().write(to: switchFile)
            d.reconcile()
            create.signal()
            equal(wait { !Sound.there.creating }, true, "the old attempt fails")
            wait(0.5) { false }
            equal(d.disturbed, false, "an error after switching off does not count")
        }
    }

    static func watchEnds() {
        ducker([#"[ -e "$HOME/go1" ] || exit 1"#, until(2)]) { d in
            equal(wait { d.disturbed }, true, "given up after three crashes")
            equal(calls().count, Identity.duckAttempts, "tried this often")
            d.reconcile()
            wait(0.5) { false }
            equal(d.disturbed, true, "opening the menu does not lift the notice")
            equal(calls().count, Identity.duckAttempts, "and starts nothing")
            go(1)
            try? FileManager.default.removeItem(at: switchFile)
            d.reconcile()
            try! Data().write(to: switchFile)
            d.reconcile()
            equal(d.disturbed, false, "off and on again starts anew")
            equal(wait { calls().count == Identity.duckAttempts + 1 }, true, "a new watch")
        }
        ducker([#"[ -e "$HOME/go1" ] || exit 1"#, until(2)]) { d in
            wait { d.disturbed }
            go(1)
            // In the terminal so fast that the app does not see the off
            try? FileManager.default.removeItem(at: switchFile)
            try! Data().write(to: switchFile)
            equal(wait { !d.disturbed && calls().count == Identity.duckAttempts + 1 }, true,
                  "off and on between two looks starts anew without opening the menu")
        }
        // The Python of the core is missing for a moment, for instance during an update
        let python = Core.bundle.python, gone = python.appendingPathExtension("gone")
        try! FileManager.default.moveItem(at: python, to: gone)
        ducker([on, until(1)]) { d in
            equal(Sound.there.tapThere, false, "no watch without Python")
            try! FileManager.default.moveItem(at: gone, to: python)
            equal(wait { Sound.there.tapThere }, true, "the next attempt works")
            equal(d.disturbed, false, "one failed start is not a disturbance yet")
        }
        try! FileManager.default.moveItem(at: python, to: gone)
        ducker([on, until(1)]) { d in
            equal(wait { d.disturbed }, true, "if it stays away, the ducker gives up")
            try! FileManager.default.moveItem(at: gone, to: python)
        }
        ducker([#"sleep "$(( N == 5 ? 30 : 1 )).2"; exit 1"#]) { d in
            equal(wait { calls().count >= 5 }, true, "after a stable run old crashes do not count")
            equal(d.disturbed, false, "four crashes with a stable run in between")
        }
    }
}
