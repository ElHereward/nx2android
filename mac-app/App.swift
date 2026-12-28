import SwiftUI

/// `@State` is a macro in newer versions of SwiftUI, and only Xcode has its plugin, not the command line tools.
/// The type behind it works with both.
typealias Local = SwiftUI.State

@main
struct Nx2androidApp: App {
    @NSApplicationDelegateAdaptor private var delegate: AppDelegate
    @StateObject private var store = Store()

    var body: some Scene {
        Window("nx2android", id: "main") {
            ContentView()
                .environmentObject(store)
                .frame(minWidth: 880, minHeight: 580)
                .onAppear {
                    delegate.store = store
                    store.start()
                    #if TESTCOPY
                    TestDriver.start(store)
                    #endif
                }
        }
        .defaultSize(width: 1080, height: 780)
        .commands {
            CommandGroup(replacing: .newItem) {
                Button(text("Add a Game…", "Spiel hinzufügen …")) { chooseGame(store) }.keyboardShortcut("o")
            }
            CommandGroup(replacing: .help) {
                SupportedGamesButton()
                Divider()
                Button(text("Show the Logs", "Protokolle zeigen")) { store.showLogs() }
                Button(text("Create an Error Report", "Fehlerbericht erstellen")) { store.report(store.selected) }
            }
        }
        Window(text("Supported Games", "Unterstützte Spiele"), id: "profiles") {
            SupportedGames().environmentObject(store).frame(minWidth: 560, minHeight: 380)
        }
        .defaultSize(width: 680, height: 560)
        Settings { SettingsView().environmentObject(store) }
    }
}

private struct SupportedGamesButton: View {
    @Environment(\.openWindow) private var openWindow
    var body: some View { Button(text("Supported Games", "Unterstützte Spiele")) { openWindow(id: "profiles") } }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    var store: Store?

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        guard store?.isBusy == true else { return .terminateNow }
        let alert = NSAlert()
        alert.messageText = text("Cancel and quit?", "Abbrechen und beenden?")
        alert.informativeText = text("nx2android is still working. What is finished so far is kept for the next try.",
                                     "nx2android arbeitet noch. Was schon fertig ist, bleibt für den nächsten Versuch erhalten.")
        alert.addButton(withTitle: text("Cancel and Quit", "Abbrechen und beenden"))
        alert.addButton(withTitle: text("Keep Working", "Weiterarbeiten"))
        return alert.runModal() == .alertFirstButtonReturn ? .terminateNow : .terminateCancel
    }

    func applicationWillTerminate(_ notification: Notification) { store?.backend.stop() }
}

let dumpEndings = ["nsp", "nsz", "xci", "xcz", "nup"]

@MainActor
func chooseGame(_ store: Store) {
    let panel = NSOpenPanel()
    panel.canChooseDirectories = true
    panel.allowsMultipleSelection = true
    panel.message = text("Choose the NSP, NSZ, XCI, XCZ or NUP files of a game with its updates and DLC, or their folder",
                         "Wähle die NSP-, NSZ-, XCI-, XCZ- oder NUP-Dateien eines Spiels mit Updates und DLC, oder ihren Ordner")
    if panel.runModal() == .OK { store.open(panel.urls) }
}

@MainActor
func choosePath(folders: Bool, files: Bool = false, start: String? = nil, prompt: String? = nil, message: String? = nil) -> URL? {
    let panel = NSOpenPanel()
    panel.canChooseDirectories = folders
    panel.canChooseFiles = files
    panel.canCreateDirectories = folders
    if let start { panel.directoryURL = URL(fileURLWithPath: start) }
    if let prompt { panel.prompt = prompt }
    if let message { panel.message = message }
    return panel.runModal() == .OK ? panel.url : nil
}

/// Ask before something that cannot simply be repeated.
@MainActor
func confirm(_ title: String, _ message: String, button: String, destructive: Bool = false) -> Bool {
    let alert = NSAlert()
    alert.messageText = title
    alert.informativeText = message
    alert.addButton(withTitle: button).hasDestructiveAction = destructive
    alert.addButton(withTitle: text("Cancel", "Abbrechen"))
    return alert.runModal() == .alertFirstButtonReturn
}
