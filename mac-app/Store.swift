import AppKit
import SwiftUI

/// What the windows show. Asks the backend again and again, which also notices changes made in a terminal.
@MainActor
final class Store: ObservableObject {
    @Published private(set) var state = AppState()
    @Published private(set) var isLoaded = false
    @Published private(set) var lines: [String] = []
    @Published private(set) var icons: [String: NSImage] = [:]
    @Published private(set) var isReporting = false
    @Published private(set) var isAdding = false
    @Published var selection: String?
    @Published var iconDraft: IconDraft?
    @Published var problem: String? {
        didSet { if let problem { note("shows the problem: \(problem)") } }
    }
    @AppStorage("serial") private var chosenSerial = ""

    let backend = Backend()
    private var nextLine = 0
    private var isStopped = false
    private var activity: NSObjectProtocol?
    private var loop: Task<Void, Never>?

    var selected: Game? { state.games.first { $0.name == selection } }
    var device: Device? { state.devices.first { $0.serial == state.serial } }
    var isBusy: Bool { state.job?.isRunning == true }

    /// Its own task: one of the window ends as soon as the window is hidden.
    func start() {
        if loop == nil { loop = Task { await run() } }
    }

    private func run() async {
        backend.onExit = { [weak self] in
            self?.isStopped = true
            self?.problem = explanation(of: "backend")
        }
        do {
            try backend.start()
        } catch {
            isStopped = true
            isLoaded = true
            problem = error.localizedDescription
        }
        while !isStopped && !Task.isCancelled {
            await refresh()
            // The first answers come within a second. In the background, nobody looks.
            let isReading = !state.devicesKnown || state.games.contains { $0.state == "reading" }
            try? await Task.sleep(for: .seconds(isBusy || isReading ? 0.5 : NSApp.isActive ? 2 : 6))
        }
    }

    func refresh() async {
        do {
            let new = try await backend.ask(AppState.self, "state", ["serial": chosenSerial])
            if new != state { state = new }
            stayAwake()
            isLoaded = true
            if selected == nil { selection = state.job.map(\.game).flatMap { $0.isEmpty ? nil : $0 } ?? state.games.first?.name }
            await readOutput()
            await loadIcons()
        } catch {
            if !isStopped { problem = error.localizedDescription }
        }
    }

    /// While a job runs, the Mac must not sleep, and macOS must not slow down this app because another window covers it.
    private func stayAwake() {
        if isBusy, activity == nil {
            activity = ProcessInfo.processInfo.beginActivity(options: .userInitiated, reason: "nx2android works on a game")
        } else if !isBusy, let running = activity {
            ProcessInfo.processInfo.endActivity(running)
            activity = nil
        }
    }

    private func readOutput() async {
        guard state.job != nil, let output = try? await backend.ask(Output.self, "output", ["start": nextLine]) else { return }
        nextLine = output.next
        if !output.lines.isEmpty { lines = Array((lines + output.lines).suffix(5000)) }
    }

    private func loadIcons() async {
        for game in state.games where !game.icon.isEmpty && icons[game.icon] == nil {
            let file = FileManager.default.temporaryDirectory.appending(path: "nx2android-\(UUID().uuidString).png")
            defer { try? FileManager.default.removeItem(at: file) }
            let found = try? await backend.ask(Bool.self, "icon", ["game": game.name, "out": file.path])
            icons[game.icon] = (found == true ? NSImage(data: (try? Data(contentsOf: file)) ?? Data()) : nil) ?? NSImage()
        }
    }

    func icon(of game: Game) -> NSImage? {
        icons[game.icon].flatMap { $0.isValid && $0.size.width > 0 ? $0 : nil }
    }

    func choose(_ device: Device) {
        chosenSerial = device.serial
        Task { await refresh() }
    }

    // MARK: Jobs

    /// Start a job and show its output from the beginning.
    func startJob(_ action: String, _ options: [String: Any?] = [:]) {
        perform { [self] in
            try await backend.send(action, options)
            lines = []
            nextLine = 0
        }
    }

    func start(_ steps: [StepKind], of game: Game, replaceSigner: Bool = false) {
        startJob("run", ["game": game.name, "steps": steps.map(\.rawValue), "serial": state.serial, "replaceSigner": replaceSigner])
    }

    func cancel() { perform { [self] in try await backend.send("cancel") } }

    // MARK: Options

    func set(_ option: String, _ value: OptionValue?, of game: Game) {
        perform { [self] in try await backend.send("set_option", ["game": game.name, "name": option, "value": value?.json]) }
    }

    // MARK: Files

    /// Take over dropped or chosen files: the dumps of a game, or a picture for the icon.
    func open(_ files: [URL]) {
        guard !files.isEmpty else { return }
        let pictures = files.filter { ["png", "jpg", "jpeg", "webp", "heic"].contains($0.pathExtension.lowercased()) }
        if pictures.count == files.count {
            if let game = selected {
                openPicture(files[0], for: game)
            } else {
                problem = text("Add a game first, then its icon.", "Füge zuerst ein Spiel hinzu, dann sein Icon.")
            }
            return
        }
        isAdding = true
        perform { [self] in
            defer { isAdding = false }
            selection = try await backend.ask(String.self, "add", ["paths": files.map(\.path), "selected": selection])
        }
    }

    func openPicture(_ file: URL, for game: Game, square: [Int]? = nil) {
        if let picture = loadPicture(file) {
            iconDraft = IconDraft(game: game, picture: picture, square: square)
        } else {
            problem = explanation(of: "picture")
        }
    }

    // MARK: Logs

    func note(_ text: String) {
        Task { _ = try? await backend.send("note", ["text": text]) }
    }

    func showLogs() {
        NSWorkspace.shared.open(URL(fileURLWithPath: state.pictures).deletingLastPathComponent().appending(path: "mac-app/logs"))
    }

    /// Pack all logs that matter into one file and show it.
    func report(_ game: Game?) {
        guard !isReporting else { return }
        isReporting = true
        perform { [self] in
            defer { isReporting = false }
            let path = try await backend.ask(String.self, "report", ["game": game?.name ?? "", "serial": state.serial])
            NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: path)])
        }
    }

    func perform(_ work: @escaping () async throws -> Void) {
        Task {
            do { try await work() } catch { problem = error.localizedDescription }
            await refresh()
        }
    }
}
