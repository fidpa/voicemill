// Actions.swift - actions for the Shortcuts app (App Intents)
//
// Every action calls a command of the core (ActionsRun.swift). Titles, descriptions and defaults
// stand here as fixed values and not in Texts.swift: the build reads them from the source code
// (appintentsmetadataprocessor in app/build.sh), and a reference to another file would make the
// action disappear without an error.
//
// Created shortcuts depend on the identifiers (persistentIdentifier), on the names of the
// parameters and on the raw values of the choices. Whoever changes one of them breaks the
// shortcuts; app/check_bundle.py compares all of them with a list.
import AppIntents
import Foundation

enum PauseChoice: String, AppEnum {
    case pause, resume, toggle

    static let typeDisplayRepresentation: TypeDisplayRepresentation = "Pause or resume"
    static let caseDisplayRepresentations: [PauseChoice: DisplayRepresentation] = [
        .pause: "Pause", .resume: "Resume", .toggle: "Pause/Resume",
    ]
}

enum MuteChoice: String, AppEnum {
    case mute, unmute

    static let typeDisplayRepresentation: TypeDisplayRepresentation = "Mute or unmute"
    static let caseDisplayRepresentations: [MuteChoice: DisplayRepresentation] = [
        .mute: "Mute", .unmute: "Unmute",
    ]
}

struct SpeakText: AppIntent {
    static let persistentIdentifier = "SpeakText"
    static let title: LocalizedStringResource = "Speak with voicemill"
    static let description = IntentDescription(
        "Speaks a text on this Mac, with the voice and the tempo from the menu of voicemill. If voicemill is muted, it stays silent.")

    @Parameter(title: "Text", inputOptions: String.IntentInputOptions(multiline: true))
    var text: String

    @Parameter(title: "Wait until finished",
               description: "The shortcut continues only after the text has been spoken.",
               default: false)
    var wait: Bool

    static var parameterSummary: some ParameterSummary {
        Summary("Speak \(\.$text) with voicemill") { \.$wait }
    }

    func perform() async throws -> some IntentResult {
        try await ActionsRun.speak(text, wait: wait)
        return .result()
    }
}

struct StopSpeaking: AppIntent {
    static let persistentIdentifier = "StopSpeaking"
    static let title: LocalizedStringResource = "Stop voicemill"
    static let description = IntentDescription(
        "Ends what voicemill is speaking on this Mac right now. Waiting answers stay.")

    static var parameterSummary: some ParameterSummary { Summary("Stop voicemill") }

    func perform() async throws -> some IntentResult {
        try await ActionsRun.stop()
        return .result()
    }
}

struct SetPause: AppIntent {
    static let persistentIdentifier = "SetPause"
    static let title: LocalizedStringResource = "Pause voicemill"
    static let description = IntentDescription(
        "Pauses what voicemill is speaking on this Mac and what is waiting, or lets it speak on. A pause ends by itself after 30 minutes.")

    @Parameter(title: "Action", default: .pause)
    var choice: PauseChoice

    static var parameterSummary: some ParameterSummary {
        Summary("\(\.$choice) voicemill")
    }

    func perform() async throws -> some IntentResult {
        try await ActionsRun.pause(choice)
        return .result()
    }
}

struct SetMute: AppIntent {
    static let persistentIdentifier = "SetMute"
    static let title: LocalizedStringResource = "Mute voicemill"
    static let description = IntentDescription(
        "Mutes or unmutes voicemill on all your devices. Unmute lifts every mute, including one you set by hand.")

    @Parameter(title: "Action", default: .mute)
    var choice: MuteChoice

    // 2 hours, but in minutes: Shortcuts takes only the number from the default and shows it in
    // minutes (measured on Stimmwerk under macOS 27.3). app/check_bundle.py rejects another unit
    @Parameter(title: "Duration", description: "1 minute to 24 hours, after that voicemill speaks again.",
               defaultValue: 120, defaultUnit: .minutes, supportsNegativeNumbers: false)
    var duration: Measurement<UnitDuration>

    static var parameterSummary: some ParameterSummary {
        // With the type name, because Xcode 16.4 in the CI does not find it here by itself
        When(\SetMute.$choice, .equalTo, MuteChoice.mute) {
            Summary("\(\.$choice) voicemill for \(\.$duration)")
        } otherwise: {
            Summary("\(\.$choice) voicemill")
        }
    }

    func perform() async throws -> some IntentResult {
        switch choice {
        case .mute: try await ActionsRun.mute(duration)
        case .unmute: try await ActionsRun.unmute()
        }
        return .result()
    }
}

struct SetVolume: AppIntent {
    static let persistentIdentifier = "SetVolume"
    static let title: LocalizedStringResource = "Set voicemill volume"
    static let description = IntentDescription(
        "Sets how loud voicemill speaks on this Mac. The volume of the Mac stays as it is.")

    // Without inclusiveRange: with a range macOS asks back for a value outside of it, and the shortcut
    // waits; this way ActionsRun reports the error at once. A number field, because a slider without a
    // range goes from 0 to 1 and turns 30 into "3,000 %" (seen on Stimmwerk under macOS 27.3). Double
    // stays: created shortcuts depend on the type. app/check_bundle.py rejects range and slider
    @Parameter(title: "Percent", default: 50, controlStyle: .field)
    var percent: Double

    static var parameterSummary: some ParameterSummary {
        Summary("Set the volume of voicemill to \(\.$percent) percent")
    }

    func perform() async throws -> some IntentResult {
        try await ActionsRun.volume(percent)
        return .result()
    }
}
