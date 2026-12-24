// CoreAudio.swift - hanging coreaudiod: restart on a click and a notification
//
// Whether coreaudiod hangs is determined by the service (standstill.CoreAudio in
// tools/standstill.py), which writes it as core_audio into the state file. The app never restarts
// coreaudiod on its own: whether someone is on a call or recording right now only coreaudiod
// knows. macOS asks for the password, the app neither sees nor stores it.
import AppKit
import UserNotifications

enum CoreAudioRestart {
    /// Exit codes of command
    static let notFound: Int32 = 3

    /// Fixed text without inserted values, because it runs as root. SIGTERM first: that was enough
    /// on 2026-12-24 (seen on Stimmwerk). If the same process does not end within 5 s, SIGKILL
    /// follows (needed on 2026-10-09). Empty output of pgrep or several PIDs end before the first
    /// signal
    static let command = "old=$(/usr/bin/pgrep -x coreaudiod); "
        + "case $old in ''|*[!0-9]*) exit 3;; esac; "
        + "/bin/kill -TERM $old || exit 4; "
        + "i=0; while [ $i -lt 10 ]; do /bin/sleep 0.5; "
        + "[ x$(/usr/bin/pgrep -x coreaudiod) = x$old ] || exit 0; i=$((i+1)); done; "
        + "/bin/kill -KILL $old || exit 4"

    /// command contains neither quotation marks nor a backslash and so fits into the AppleScript
    /// text
    static func process() -> Process {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/usr/bin/osascript")
        p.arguments = ["-e", "do shell script \"\(command)\" with prompt "
            + "\"\(Texts.coreAudioPassword)\" with administrator privileges"]
        p.environment = Core.environment
        return p
    }

    /// osascript reports the cancel in the password dialog with the number -128
    static func cancelled(_ run: Run) -> Bool { run.error.contains("(-128)") }
}

/// One notification per hang. Off by default; macOS asks for permission when it is turned on
final class CoreAudioNotification: NSObject, UNUserNotificationCenterDelegate {
    private let center = UNUserNotificationCenter.current()
    /// macOS does not allow notifications from voicemill
    private(set) var denied = false
    var changed: (() -> Void)?

    var on: Bool { UserDefaults.standard.bool(forKey: Identity.coreAudioNotify) }

    override init() {
        super.init()
        center.delegate = self
    }

    /// Read the permission anew, it may have changed in the System Settings
    func permissionRead() {
        center.getNotificationSettings { settings in
            let denied = settings.authorizationStatus == .denied
            DispatchQueue.main.async {
                guard denied != self.denied else { return }
                self.denied = denied
                self.changed?()
            }
        }
    }

    /// done gets the reason if macOS does not give permission, otherwise nil. The switch turns on
    /// only with the permission
    func toggle(done: @escaping (String?) -> Void) {
        guard !on else {
            UserDefaults.standard.set(false, forKey: Identity.coreAudioNotify)
            return done(nil)
        }
        center.requestAuthorization(options: [.alert]) { allowed, error in
            DispatchQueue.main.async {
                UserDefaults.standard.set(allowed, forKey: Identity.coreAudioNotify)
                self.denied = !allowed
                done(allowed ? nil : [Texts.coreAudioNotifyDenied, error?.localizedDescription]
                    .compactMap { $0 }.joined(separator: "\n\n"))
            }
        }
    }

    /// hung from the state file: nil means unknown and changes nothing. Only false lifts the
    /// record, otherwise every restart of the service in the same hang would bring a new one
    func reconcile(_ hung: Bool?) {
        let store = UserDefaults.standard
        if hung == false, store.bool(forKey: Identity.coreAudioNotified) {
            store.set(false, forKey: Identity.coreAudioNotified)
            center.removeDeliveredNotifications(withIdentifiers: [Identity.coreAudioNotificationID])
        }
        guard hung == true, on, !store.bool(forKey: Identity.coreAudioNotified) else { return }
        store.set(true, forKey: Identity.coreAudioNotified)
        let content = UNMutableNotificationContent()
        content.title = Texts.coreAudioHung
        content.body = Texts.coreAudioNotification
        center.add(UNNotificationRequest(identifier: Identity.coreAudioNotificationID,
                                         content: content, trigger: nil)) { error in
            guard error != nil else { return }
            // Not delivered does not count as notified
            DispatchQueue.main.async { store.set(false, forKey: Identity.coreAudioNotified) }
        }
    }

    /// Show it even while the app is in front, for instance with the menu open
    func userNotificationCenter(_ center: UNUserNotificationCenter,
                                willPresent notification: UNNotification,
                                withCompletionHandler done:
                                    @escaping (UNNotificationPresentationOptions) -> Void) {
        done([.banner, .list])
    }
}
