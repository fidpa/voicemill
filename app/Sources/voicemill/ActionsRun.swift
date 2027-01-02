// ActionsRun.swift - what the actions for the Shortcuts app call at the core
//
// Speaking takes the core, the voice and the tempo of the menu (SelectionState); on a cold start it
// waits until the menu has determined them. The other actions start no service and therefore
// always take the core in the bundle: it is as new as the actions themselves. Nothing here runs
// over the main thread, otherwise an open dialog of the app would hold up every action.
import AppIntents
import Foundation

/// A sentence that the Shortcuts app shows as the error of the action
struct ActionError: Error, Equatable, CustomLocalizedStringResourceConvertible {
    let sentence: String

    var localizedStringResource: LocalizedStringResource { "\(sentence)" }
}

/// Core, voice and tempo with which "Speak a sample" in the menu speaks as well
struct Selection: Equatable, Sendable {
    let core: Core
    let voice: String
    let tempo: String
}

/// Last selection of the menu, readable for the actions from every thread
final class SelectionState: @unchecked Sendable {
    static let shared = SelectionState()

    private let lock = NSLock()
    private var selection: Selection?
    private var called = false

    func set(_ new: Selection) { lock.withLock { selection = new } }

    /// Whether an action has run since the start of the app; then it probably started the app
    var actionCalled: Bool { lock.withLock { called } }
    func actionBegins() { lock.withLock { called = true } }

    /// The selection as soon as the menu knows it; nil if that takes longer than deadline
    func waitFor(_ deadline: TimeInterval) async throws -> Selection? {
        let end = ContinuousClock.now + .seconds(deadline)
        while true {
            if let selection = lock.withLock({ selection }) { return selection }
            if ContinuousClock.now >= end { return nil }
            try await Task.sleep(for: .milliseconds(50))
        }
    }
}

enum ActionsRun {
    /// selected: text from another program (ReadSelection.swift), the core speaks it at once. Returns
    /// whether the model has to load for it first
    @discardableResult
    static func speak(_ text: String, wait: Bool, selected: Bool = false,
                      deadline: TimeInterval = Identity.actionCoreDeadline) async throws -> Bool {
        SelectionState.shared.actionBegins()
        guard let selection = try await SelectionState.shared.waitFor(deadline) else {
            throw ActionError(sentence: Texts.actionCoreUnknown)
        }
        let core = selection.core
        // Without models the service would accept the job and fail only after that, unnoticed
        let models = try await run(core.process(core.modelsScript, ["check", "--json"]))
        guard let present = models.json["complete"] as? Bool else { throw error(models, core) }
        guard present else { throw ActionError(sentence: Texts.actionModelsMissing) }

        let source = (selected ? Identity.selectedSource : Identity.actionSource) + UUID().uuidString
        let p = core.speak(["-v", selection.voice, "-t", selection.tempo,
                            "--louder", Identity.sampleLouder, "--source", source]
                           + (wait ? ["--wait"] : [])
                           + (selected ? [Identity.selectedOption] : []))
        do {
            let result = try await run(p, input: Data(text.utf8))
            // The clone the hooks point to can be older than the app
            if selected, result.rc == 2, result.message.contains(Identity.selectedOption) {
                throw ActionError(sentence: Texts.readingCoreTooOld)
            }
            try check(result, core)
            return selected && result.out.contains(Identity.selectedLoading)
        } catch let abort as CancellationError {
            // The job may have been accepted already. Only now, after the end of the call: a stop
            // before that would not hit it yet
            Call.start(core.speak(["--stop", "--source", source]), on: .global()) { _ in }
            throw abort
        }
    }

    static func stop() async throws {
        try check(await hook(["key-stop"]))
    }

    static func pause(_ choice: PauseChoice) async throws {
        let option: String
        switch choice {
        case .pause: option = "--pause"
        case .resume: option = "--resume"
        case .toggle: option = "--pause-toggle"
        }
        SelectionState.shared.actionBegins()
        let result = try await run(Core.bundle.speak([option, "--json"]))
        // If nothing sounds, there is nothing to pause: an automation is not to fail over that
        if result.json["reason"] as? String == Identity.pauseEmpty { return }
        try check(result)
    }

    static func mute(_ duration: Measurement<UnitDuration>) async throws {
        guard let minutes = minutes(duration) else {
            throw ActionError(sentence: Texts.actionDurationLimits)
        }
        try check(await hook(["key-mute", "\(minutes)\(Identity.muteUnit)"]))
    }

    static func unmute() async throws {
        try check(await hook(["key-unmute"]))
    }

    static func volume(_ percent: Double) async throws {
        // Any number can come from a variable of the shortcut, NaN too
        guard percent >= 0, percent <= 100 else {
            throw ActionError(sentence: Texts.actionVolumeLimits)
        }
        try check(await hook(["volume", "\(Int(percent.rounded()))", "--json"]))
    }

    /// Whole minutes, rounded up; nil outside the limits of the core (MUTE_DURATION_LIMITS in the
    /// hook script), which would only say "is not a duration" there. The subtraction catches
    /// remainders of the conversion: 1.1 hours are a little more than 66 minutes as a Double
    static func minutes(_ duration: Measurement<UnitDuration>) -> Int? {
        let value = duration.converted(to: .minutes).value
        let rest = 1e-6
        guard value >= Double(Identity.muteMinuteLimits.lowerBound) - rest,
              value <= Double(Identity.muteMinuteLimits.upperBound) + rest else { return nil }
        return Int((value - rest).rounded(.up))
    }

    private static func hook(_ arguments: [String]) async throws -> Run {
        SelectionState.shared.actionBegins()
        return try await run(Core.bundle.process(Core.bundle.hookScript, arguments))
    }

    private static func check(_ run: Run, _ core: Core = .bundle) throws {
        if run.rc != 0 { throw error(run, core) }
    }

    /// Sentence of the core without the time with which speech_service.py begins its messages
    private static func error(_ run: Run, _ core: Core) -> ActionError {
        if run.rc == Run.notStarted {
            return ActionError(sentence: core.inBundle ? Texts.actionCoreDoesNotStart
                : Texts.actionCloneDoesNotStart(core.dir.path))
        }
        let sentence = run.message.replacingOccurrences(of: #"^\d\d:\d\d:\d\d "#, with: "",
                                                        options: .regularExpression)
        return ActionError(sentence: sentence)
    }

    /// Run the process; if the user aborts the shortcut, it ends, and the call throws
    /// CancellationError
    private static func run(_ p: Process, input: Data? = nil) async throws -> Run {
        let abort = Abort(p)
        let result = await withTaskCancellationHandler {
            await withCheckedContinuation { continuation in
                Call.start(p, input: input, on: .global(),
                           started: { abort.started() }) { continuation.resume(returning: $0) }
            }
        } onCancel: {
            abort.abort()
        }
        try Task.checkCancellation()
        return result
    }
}

/// Ends a process at most when it is running: terminate before the start ends the app
private final class Abort: @unchecked Sendable {
    private let lock = NSLock()
    private let process: Process
    private var running = false
    private var aborted = false

    init(_ process: Process) { self.process = process }

    func started() {
        lock.withLock {
            running = true
            if aborted { process.terminate() }
        }
    }

    func abort() {
        lock.withLock {
            aborted = true
            if running { process.terminate() }
        }
    }
}
