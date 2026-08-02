import ServiceManagement

// Launch-at-login via SMAppService (macOS 13+). A menu bar tool's whole value is
// staying resident; registering the main app makes launchd relaunch it on login.
//
// Caveat: register() records the *current* bundle's path. It only behaves when the
// app runs from a stable location like /Applications (see install.sh) — running the
// ad-hoc bundle straight out of the build tree's dist/ would pin a path that the
// next rebuild deletes, and running the bare `.build/debug/CooldownBar` binary has
// no bundle to register at all (register() throws → we surface as "not enabled").
@MainActor
@Observable
final class LoginItem {
    var enabled: Bool

    init() {
        enabled = Self.isEnabled
    }

    private static var isEnabled: Bool {
        SMAppService.mainApp.status == .enabled
    }

    /// Flip registration. Returns false if the OS rejected it (e.g. running from
    /// the build tree, not installed) so the caller can keep the UI honest.
    @discardableResult
    func toggle() -> Bool {
        let wantOn = !enabled
        var ok = true
        do {
            if wantOn {
                try SMAppService.mainApp.register()
            } else {
                try SMAppService.mainApp.unregister()
            }
        } catch {
            ok = false
        }
        // Trust the system's reported state, not our intent — register() can
        // succeed-but-pend approval, or fail silently for an unbundled binary.
        enabled = Self.isEnabled
        return ok
    }
}
