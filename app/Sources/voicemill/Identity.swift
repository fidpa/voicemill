// Identity.swift - names and values of the app in one place
//
// Together with Texts.swift and app/identity.sh, this is where names change between Stimmwerk and
// voicemill. The values for the sample are the same as the defaults of the stop hook
// (SPEAK_VOICE, SPEAK_TEMPO, SPEAK_LOUDER in integrations/claude-code).
import Foundation

enum Identity {
    /// Subdirectory of the core in Contents/Resources, like CORE in app/identity.sh
    static let core = "voicemill"
    /// Script of the core that starts and addresses the speech service
    static let speakScript = "speak.sh"
    static let sampleVoice = "marketing"
    static let sampleTempo = "1.1"
    static let sampleLouder = "8"
}
