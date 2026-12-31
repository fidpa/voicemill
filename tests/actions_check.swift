// actions_check.swift - checks for app/Sources/voicemill/Actions.swift and ActionsRun.swift
//
// Compiled and started by tests/test_actions_app.py, together with Core.swift, Identity.swift and
// Texts.swift. The core is a fake in the directory of the program (Bundle.main) and one next to it
// as a clone: both write call and stdin to $HOME and do what stands in "behavior" there. No run
// speaks, switches or starts a service. What the Shortcuts app does itself (ask for parameters,
// show errors, abort) only the running app shows. Exit 0 if everything is right; one line per
// mismatch, the count at the end.
import Foundation

@main
enum Check {
    static var checked = 0, wrong = 0
    static let home = URL(fileURLWithPath: ProcessInfo.processInfo.environment["HOME"]!)
    static let clone = home.appendingPathComponent("clone")
    static let hook = Core.bundle.hookScript.path

    static func equal<W: Equatable>(_ actual: W, _ wanted: W, _ what: String) {
        checked += 1
        if actual != wanted {
            wrong += 1
            print("WRONG: \(what): \(actual), expected \(wanted)")
        }
    }

    // MARK: Fake core

    /// Shell text the fake core runs after writing down; $KIND is speak or python
    static func behavior(_ text: String) {
        try! text.write(to: home.appendingPathComponent("behavior"), atomically: true, encoding: .utf8)
    }
    static let modelsPresent = #"case "$*" in *models.py*) echo '{"complete": true}'; exit 0;; esac"#

    static func read(_ name: String) -> String {
        (try? String(contentsOf: home.appendingPathComponent(name), encoding: .utf8)) ?? ""
    }
    /// Calls since the last reading, each "CORE KIND ARGUMENTS"
    static func calls() -> [String] {
        let lines = read("calls").split(separator: "\n").map(String.init)
        try? FileManager.default.removeItem(at: home.appendingPathComponent("calls"))
        return lines
    }
    static func waitFor(_ what: String, _ condition: () -> Bool) async {
        let end = Date() + 15
        while !condition() {
            guard Date() < end else { return equal(false, true, "\(what) did not come") }
            try? await Task.sleep(for: .milliseconds(20))
        }
    }

    /// "ok", the sentence of the error or "aborted"
    static func result(_ action: () async throws -> Void) async -> String {
        do {
            try await action()
            return "ok"
        } catch let e as ActionError {
            // What the Shortcuts app shows is exactly the sentence
            equal(String(localized: e.localizedStringResource), e.sentence, "text of the error")
            return e.sentence
        } catch is CancellationError {
            return "aborted"
        } catch {
            return "other error: \(error)"
        }
    }

    static func main() async {
        await coldStart()
        await speak()
        await longTexts()
        await abort()
        await stopAndPause()
        await muteAndUnmute()
        await volume()
        await atOnce()
        await openDialog()
        await withoutPython()
        print("\(checked) checked, \(wrong) wrong")
        exit(wrong == 0 ? 0 : 1)
    }

    // MARK: Cases

    static func coldStart() async {
        behavior(modelsPresent)
        equal(SelectionState.shared.actionCalled, false, "before the first action")
        equal(await result { try await ActionsRun.speak("Hello", wait: false, deadline: 0.2) },
              Texts.actionCoreUnknown, "menu does not know the core")
        equal(SelectionState.shared.actionCalled, true, "after the first action")
        let waiting = Task { try await ActionsRun.speak("Hello", wait: false) }
        try? await Task.sleep(for: .milliseconds(100))
        waiting.cancel()
        equal(await result { try await waiting.value }, "aborted", "abort before the selection")
        equal(calls(), [], "no call without a selection")
        // The other actions do not wait for the menu
        equal(await result { try await ActionsRun.unmute() }, "ok", "unmute on a cold start")
        _ = calls()

        async let spoken = result {
            try await ActionsRun.speak("Hello", wait: false, deadline: 10)
        }
        try? await Task.sleep(for: .milliseconds(200))
        SelectionState.shared.set(Selection(
            core: Core(dir: clone, python: clone.appendingPathComponent(Identity.pythonInClone),
                       inBundle: false),
            voice: "lecturer", tempo: "1.15"))
        equal(await spoken, "ok", "selection comes during the wait")
        equal(calls().count, 2, "after that models and speaking")
    }

    /// Arguments of the last speaking without the UUID of the source, the source separately
    static func split(_ line: String) -> (without: String, source: String) {
        var parts = line.split(separator: " ").map(String.init)
        guard let i = parts.firstIndex(of: "--source"), i + 1 < parts.count else { return (line, "") }
        let source = parts.remove(at: i + 1)
        return (parts.joined(separator: " "), source)
    }

    static func speak() async {
        behavior(modelsPresent)
        let base = "clone speak -v lecturer -t 1.15 --louder 8 --source"
        var sources: Set<String> = []
        for (wait, wanted) in [(false, base), (true, base + " --wait")] {
            let action = SpeakText()
            action.text = "-v Greetings from the café\nsecond line"
            action.wait = wait
            equal(await result { _ = try await action.perform() }, "ok", "speak")
            let lines = calls()
            equal(lines.first, "clone python \(clone.path)/tools/models.py check --json", "models")
            let (without, source) = split(lines.last ?? "")
            equal(without, wanted, "call, wait \(wait)")
            equal(source.hasPrefix("shortcut-") && source.count == 45, true, "source \(source)")
            sources.insert(source)
            equal(read("input"), action.text, "stdin")
        }
        equal(sources.count, 2, "a source of its own per job")

        behavior(#"echo '{"complete": false}'; exit 3"#)
        equal(await result { try await ActionsRun.speak("Hello", wait: false) },
              Texts.actionModelsMissing, "without models")
        equal(calls().count, 1, "no job without models")
        // A failed check is not "models missing"
        behavior("echo 'ModuleNotFoundError: x' >&2; exit 1")
        equal(await result { try await ActionsRun.speak("Hello", wait: false) },
              "ModuleNotFoundError: x", "check of the models failed")
        equal(calls().count, 1, "no job after that")
        behavior(modelsPresent + "\necho '12:00:00 Before' >&2; echo '12:00:01 Unknown voice: lecturer' >&2; exit 1")
        equal(await result { try await ActionsRun.speak("Hello", wait: false) },
              "Unknown voice: lecturer", "sentence without the time")
        // Stopped or expired: the core ends with 0
        behavior(modelsPresent + "\n" + #"echo '{"aborted": true}'"#)
        equal(await result { try await ActionsRun.speak("Hello", wait: true) }, "ok", "stopped")
        _ = calls()
    }

    static func longTexts() async {
        let long = String(repeating: "Cafés ", count: 30_000)
        // Ends without reading: the writing meets a closed pipe
        behavior(modelsPresent + "\necho 'too much' >&2; exit 1")
        try? "1".write(to: home.appendingPathComponent("unread"), atomically: true, encoding: .utf8)
        equal(await result { try await ActionsRun.speak(long, wait: false) }, "too much",
              "core does not read the long text")
        try? FileManager.default.removeItem(at: home.appendingPathComponent("unread"))
        // Writes a lot before it reads
        try? "1".write(to: home.appendingPathComponent("writefirst"), atomically: true, encoding: .utf8)
        behavior(modelsPresent)
        equal(await result { try await ActionsRun.speak(long, wait: false) }, "ok",
              "core writes before it reads")
        equal(read("input").utf8.count, long.utf8.count, "length of the text")
        try? FileManager.default.removeItem(at: home.appendingPathComponent("writefirst"))
        _ = calls()
    }

    static func abort() async {
        behavior(modelsPresent + "\n" + #"case "$*" in *--stop*) exit 0;; esac; echo $$ > "$HOME/pid"; exec sleep 60"#)
        let run = Task { try await ActionsRun.speak("Hello", wait: true) }
        await waitFor("the job") { !read("pid").isEmpty }
        let pid = Int32(read("pid").trimmingCharacters(in: .whitespacesAndNewlines)) ?? 0
        let begin = Date()
        run.cancel()
        equal(await result { try await run.value }, "aborted", "abort while waiting")
        equal(Date().timeIntervalSince(begin) < 10, true, "ends right away")
        equal(pid > 0 && kill(pid, 0) == -1, true, "the child process has ended")
        await waitFor("the stop") { read("calls").contains("--stop") }
        let lines = calls()
        let source = split(lines.dropLast().last ?? "").source
        equal(lines.last, "clone speak --stop --source \(source)", "stops exactly this job")
    }

    static func stopAndPause() async {
        behavior("")
        equal(await result { _ = try await StopSpeaking().perform() }, "ok", "stop")
        equal(calls(), ["voicemill python -s -B \(hook) key-stop"], "call for stopping")
        for (choice, option) in [(PauseChoice.pause, "--pause"), (.resume, "--resume"),
                                 (.toggle, "--pause-toggle")] {
            behavior(#"echo '{"pause": true, "reason": "", "error": ""}'"#)
            let action = SetPause()
            action.choice = choice
            equal(await result { _ = try await action.perform() }, "ok", option)
            equal(calls(), ["voicemill speak \(option) --json"], "call \(option)")
        }
        for (json, wanted) in [(#"{"pause": false, "reason": "empty", "error": "Nothing is sounding"}"#, "ok"),
                               (#"{"pause": false, "reason": "foreign", "error": "Another computer"}"#, "Another computer"),
                               (#"{"pause": null, "reason": "", "error": "Service does not reply"}"#, "Service does not reply")] {
            behavior("echo '\(json)'; echo '12:00:00 stderr' >&2; exit 1")
            equal(await result { try await ActionsRun.pause(.toggle) }, wanted, json)
        }
        _ = calls()
    }

    static func muteAndUnmute() async {
        behavior("")
        func duration(_ value: Double, _ unit: UnitDuration) -> Measurement<UnitDuration> {
            Measurement(value: value, unit: unit)
        }
        for (d, wanted) in [(duration(2, .hours), "120m"), (duration(90, .seconds), "2m"), (duration(1, .minutes), "1m"),
                            (duration(60, .seconds), "1m"), (duration(61, .seconds), "2m"), (duration(1.1, .hours), "66m"),
                            (duration(24, .hours), "1440m")] {
            let action = SetMute()
            action.choice = .mute
            action.duration = d
            equal(await result { _ = try await action.perform() }, "ok", "\(d)")
            equal(calls(), ["voicemill python -s -B \(hook) key-mute \(wanted)"], "call \(d)")
        }
        for d in [duration(59, .seconds), duration(0, .minutes), duration(-5, .minutes), duration(86_401, .seconds),
                  duration(.nan, .minutes), duration(.infinity, .minutes)] {
            equal(await result { try await ActionsRun.mute(d) }, Texts.actionDurationLimits, "\(d)")
        }
        equal(calls(), [], "no call outside the limits")
        // Unmute needs no duration
        let unmute = SetMute()
        unmute.choice = .unmute
        equal(await result { _ = try await unmute.perform() }, "ok", "unmute")
        equal(calls(), ["voicemill python -s -B \(hook) key-unmute"], "call unmute")
        behavior("echo 'Mute switch cannot be written here' >&2; echo 'Not reached: here' >&2; exit 1")
        equal(await result { try await ActionsRun.unmute() }, "Not reached: here", "this device did not follow")
        equal(await result { try await ActionsRun.mute(duration(5, .minutes)) }, "Not reached: here", "mute likewise")
        behavior("echo 'Conversation mode: muted here. Not reached: office; it keeps playing there.'")
        equal(await result { try await ActionsRun.mute(duration(5, .minutes)) }, "ok", "another device sleeps")
        _ = calls()
    }

    static func volume() async {
        behavior("")
        for (value, wanted) in [(0.0, "0"), (49.4, "49"), (49.6, "50"), (100.0, "100")] {
            let action = SetVolume()
            action.percent = value
            equal(await result { _ = try await action.perform() }, "ok", "\(value) percent")
            equal(calls(), ["voicemill python -s -B \(hook) volume \(wanted) --json"], "call \(value)")
        }
        for value in [-1.0, 100.4, .nan, .infinity] {
            equal(await result { try await ActionsRun.volume(value) },
                  Texts.actionVolumeLimits, "\(value) percent")
        }
        equal(calls(), [], "no call outside the limits")
    }

    static func atOnce() async {
        // Each reports its beginning and ends only when the other one is there too
        behavior(#"touch "$HOME/there.$$"; i=0; while [ "$(ls "$HOME" | grep -c '^there\.')" -lt 2 ]; do i=$((i+1)); [ $i -gt 200 ] && exit 9; sleep 0.05; done"#)
        async let one = result { try await ActionsRun.stop() }
        async let two = result { try await ActionsRun.pause(.pause) }
        equal(await [one, two], ["ok", "ok"], "two actions at once")
        equal(calls().count, 2, "both ran")
    }

    /// A modal dialog of the app holds the main thread, here a block that waits for the end
    static func openDialog() async {
        behavior(modelsPresent)
        let closed = DispatchSemaphore(value: 0), open = DispatchSemaphore(value: 0)
        DispatchQueue.main.async {
            open.signal()
            equal(closed.wait(timeout: .now() + 10) == .success, true, "actions do not need the main thread")
        }
        await withCheckedContinuation { continuation in
            DispatchQueue.global().async { open.wait(); continuation.resume() }
        }
        equal(await result { _ = try await StopSpeaking().perform() }, "ok", "stop behind a dialog")
        equal(await result { try await ActionsRun.speak("Hello", wait: false) }, "ok",
              "speak behind a dialog")
        closed.signal()
        await withCheckedContinuation { continuation in DispatchQueue.main.async { continuation.resume() } }
        _ = calls()
    }

    static func withoutPython() async {
        behavior("")
        let python = Core.bundle.python
        let gone = python.appendingPathExtension("gone")
        try! FileManager.default.moveItem(at: python, to: gone)
        equal(await result { try await ActionsRun.unmute() }, Texts.actionCoreDoesNotStart, "core without Python")
        try! FileManager.default.moveItem(at: gone, to: python)
        equal(await result { try await ActionsRun.unmute() }, "ok", "with Python again")
        // A new installation of the app does not help the clone
        SelectionState.shared.set(Selection(core: Core(dir: clone, python: gone, inBundle: false),
                                            voice: "lecturer", tempo: "1.0"))
        equal(await result { try await ActionsRun.speak("Hello", wait: false) },
              Texts.actionCloneDoesNotStart(clone.path), "clone without Python")
    }
}
