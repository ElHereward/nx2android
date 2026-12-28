import SwiftUI

struct GameView: View {
    @EnvironmentObject private var store: Store
    let game: Game
    @Local private var showsOutput = false

    private var job: Job? { store.state.job.flatMap { $0.game == game.name ? $0 : nil } }
    private var remaining: [StepKind] { game.remainingSteps(hasDevice: canInstall) }
    private var canInstall: Bool { store.device != nil && store.device?.arm64 != false }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 20) {
                header
                notices
                HStack(spacing: 12) {
                    filesCard
                    appCard
                    deviceCard
                }
                .fixedSize(horizontal: false, vertical: true)
                if let job { JobView(job: job, game: game, showsOutput: $showsOutput) }
                HStack(alignment: .top, spacing: 12) {
                    IconCard(game: game)
                    SavesCard(game: game)
                }
                .fixedSize(horizontal: false, vertical: true)
                OptionsCard(game: game)
            }
            .padding(24)
            .frame(maxWidth: 940)
            .frame(maxWidth: .infinity)
        }
    }

    // MARK: Header

    private var header: some View {
        HStack(spacing: 18) {
            GameIcon(game: game, size: 88).shadow(color: .black.opacity(0.2), radius: 6, y: 3)
            VStack(alignment: .leading, spacing: 5) {
                Text(game.title).font(.title).fontWeight(.semibold).lineLimit(2)
                HStack(spacing: 8) {
                    if let info = game.info { StatusBadge(status: info.status) }
                    Text([game.info?.switch2 == true ? "Switch 2" : nil, version, game.info?.titleID].compactMap { $0 }.joined(separator: " · ")).foregroundStyle(.secondary).textSelection(.enabled)
                }
                if let tested = game.info?.tested, !tested.isEmpty {
                    Text(text("Tested: ", "Getestet: ") + tested).font(.caption).foregroundStyle(.secondary).lineLimit(2)
                }
            }
            Spacer(minLength: 12)
            mainButton
        }
    }

    private var version: String? {
        if let info = game.info { return info.display.isEmpty ? info.pack.isEmpty ? nil : info.pack : info.display }
        return game.currentPort.map { $0.display.isEmpty ? $0.version : $0.display }
    }

    @ViewBuilder private var mainButton: some View {
        if job?.isRunning == true {
            Button(role: .cancel) { store.cancel() } label: { Text(text("Cancel", "Abbrechen")).frame(minWidth: 90) }.controlSize(.large)
        } else if remaining.isEmpty {
            if game.currentPort != nil {
                Button(text("Show APK", "APK zeigen")) { showApp() }.controlSize(.large)
            }
        } else {
            Button { store.start(remaining, of: game) } label: { Text(mainTitle).frame(minWidth: 90) }
                .buttonStyle(.borderedProminent).controlSize(.large)
                .disabled(store.isBusy || remaining.contains(.port) && !store.state.missing(for: game.info).isEmpty)
        }
    }

    private var mainTitle: String {
        if remaining == [.install] { return game.isInstalled ? text("Install Again", "Erneut installieren") : text("Install", "Installieren") }
        return remaining.contains(.install) ? text("Port and Install", "Portieren und installieren") : text("Port", "Portieren")
    }

    private func showApp() {
        if let port = game.currentPort { NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: port.apk)]) }
    }

    // MARK: Notices

    @ViewBuilder private var notices: some View {
        if game.state == "error" {
            let reason = game.error.contains("base game") ? "no_base" : game.error.contains("more than one") ? "several_games" : "no_title"
            Notice(symbol: "xmark.octagon.fill", color: .red, title: text("These files cannot be read", "Diese Dateien lassen sich nicht lesen"),
                   message: explanation(of: reason) ?? game.error, detail: game.error)
        } else if let info = game.info, !info.supported {
            VStack(alignment: .leading, spacing: 0) {
                Notice(symbol: "questionmark.circle.fill", color: .orange, title: text("No profile for this game yet", "Noch kein Profil für dieses Spiel"),
                       message: explanation(of: "unsupported") ?? info.reason, detail: info.reason)
                if info.experimental {
                    Toggle(text("Try it anyway", "Trotzdem versuchen"), isOn: Binding(
                        get: { game.triesAnyway }, set: { store.set("experimental", $0 ? .bool(true) : nil, of: game) })).padding(.top, 8)
                }
            }
        } else if let info = game.info, !info.reason.isEmpty {
            Notice(symbol: "info.circle.fill", color: .blue, title: text("Good to know", "Gut zu wissen"), message: info.reason)
        }
        let missing = store.state.missing(for: game.info)
        if !missing.isEmpty {
            HStack {
                Notice(symbol: "wrench.and.screwdriver.fill", color: .orange, title: text("Something is missing for a port", "Zum Portieren fehlt noch etwas"),
                       message: missing.map(\.name).joined(separator: ", "))
                SettingsLink { Text(text("Settings…", "Einstellungen …")) }
            }
        }
    }

    // MARK: Cards

    private var filesCard: some View {
        StepCard(title: text("Game files", "Spieldateien"), symbol: "opticaldiscdrive", state: game.dumps.isEmpty ? .open : game.state == "error" ? .failed : .done,
                 detail: filesDetail) {
            Button(text("Show in Finder", "Im Finder zeigen")) { NSWorkspace.shared.open(URL(fileURLWithPath: game.folder)) }
        }
        .help(game.dumps.joined(separator: "\n"))
    }

    private var filesDetail: String {
        guard let info = game.info else {
            return game.dumps.isEmpty ? text("No longer there, add them to port again", "Nicht mehr da, zum Portieren wieder hinzufügen") : text("\(game.dumps.count) files", "\(game.dumps.count) Dateien")
        }
        var parts = [text("Game", "Spiel")]
        if info.updates > 0 { parts.append(info.updates == 1 ? "Update" : "\(info.updates) Updates") }
        if info.dlc > 0 { parts.append("\(info.dlc) DLC") }
        return parts.joined(separator: ", ") + "\n" + fileSize(game.dumpBytes)
    }

    private var appCard: some View {
        StepCard(title: "App", symbol: "hammer", state: cardState(.port, done: game.currentPort != nil && game.outdated == nil), detail: appDetail) {
            Button(game.currentPort == nil ? stepName(.port) : text("Port Again", "Neu portieren")) { store.start([.port], of: game) }
                .disabled(store.isBusy || !game.canPort || !store.state.missing(for: game.info).isEmpty)
            if game.currentPort != nil {
                Button { showApp() } label: { Image(systemName: "folder") }.help(text("Show the APK and its data in the Finder", "APK und Spieldaten im Finder zeigen"))
            }
            if game.ports.count > 1 {
                Picker("", selection: Binding(get: { game.port ?? "" }, set: { name in
                    store.perform { try await store.backend.send("choose_port", ["game": game.name, "port": name]) }
                })) { ForEach(game.ports) { Text($0.title + " (" + $0.name + ")").tag($0.name) } }
                    .labelsHidden().fixedSize()
            }
        }
    }

    private var appDetail: String {
        guard let port = game.currentPort else {
            return game.canPort ? text("The first time takes several minutes", "Beim ersten Mal dauert das einige Minuten") : text("Cannot be ported yet", "Lässt sich noch nicht portieren")
        }
        switch game.outdated {
        case "files": return text("The game files changed since", "Die Spieldateien haben sich seitdem geändert")
        case "options": return text("The options changed since", "Die Optionen haben sich seitdem geändert")
        case "version": return text("Made of another version (\(port.display))", "Aus einer anderen Version gebaut (\(port.display))")
        default: return port.name + "\n" + fileSize(port.bytes)
        }
    }

    private var deviceCard: some View {
        StepCard(title: text("Device", "Gerät"), symbol: "arrow.down.app", state: cardState(.install, done: game.isInstalled), detail: deviceDetail) {
            Button(game.isInstalled ? text("Install Again", "Erneut installieren") : stepName(.install)) { store.start([.install], of: game) }
                .disabled(store.isBusy || game.currentPort == nil || !canInstall)
            if game.isInstalled { DeviceActions(game: game).disabled(store.isBusy) }
        }
    }

    private var deviceDetail: String {
        guard let device = store.device else {
            return store.state.devices.contains { $0.state == "unauthorized" } ? explanation(of: "unauthorized") ?? "" : text("No device connected", "Kein Gerät verbunden")
        }
        if device.arm64 == false { return text("\(device.name) has no 64-bit ARM system", "\(device.name) hat kein 64-Bit-ARM-System") }
        let free = device.free.map { text("\(fileSize($0)) free", "\(fileSize($0)) frei") }
        return game.isInstalled ? text("On \(device.name), installing again keeps the save", "Auf \(device.name), der Spielstand bleibt bei einer Installation erhalten")
            : [device.name, free].compactMap { $0 }.joined(separator: "\n")
    }

    private func cardState(_ step: StepKind, done: Bool) -> CardState {
        if job?.step == step {
            if job?.isRunning == true { return .running }
            if job?.status == "failed" { return .failed }
        }
        return done ? .done : .open
    }
}

enum CardState { case open, running, done, failed }

struct StepCard<Buttons: View>: View {
    let title: String
    let symbol: String
    let state: CardState
    let detail: String
    @ViewBuilder let buttons: Buttons

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Image(systemName: state == .failed ? "exclamationmark.triangle.fill" : state == .done ? "checkmark.circle.fill" : symbol)
                    .foregroundStyle(state == .failed ? Color.red : state == .done ? .green : .secondary)
                Text(title).fontWeight(.semibold)
                Spacer()
                if state == .running { ProgressView().controlSize(.small) }
            }
            Text(detail).font(.callout).foregroundStyle(.secondary).lineLimit(2, reservesSpace: true)
            HStack { buttons }.controlSize(.small)
        }
        .padding(14)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(.background.secondary, in: RoundedRectangle(cornerRadius: 12))
        .overlay(RoundedRectangle(cornerRadius: 12).strokeBorder(state == .running ? Color.accentColor : state == .failed ? .red.opacity(0.6) : Color(nsColor: .separatorColor),
                                                                 lineWidth: state == .running ? 2 : 1))
    }
}

/// What can be changed in an app on the device without porting the game again.
private struct DeviceActions: View {
    @EnvironmentObject private var store: Store
    let game: Game

    var body: some View {
        Menu {
            Button(text("Update the Engine…", "Engine aktualisieren …")) {
                if confirm(text("Update the engine of \(game.title)?", "Engine von \(game.title) aktualisieren?"),
                           text("The app on the device gets the engine of this version of nx2android. The game is stopped; its save and its data stay.",
                                "Die App auf dem Gerät bekommt die Engine dieser Version von nx2android. Das Spiel wird beendet, Spielstand und Spieldaten bleiben erhalten."),
                           button: text("Update", "Aktualisieren")) {
                    store.startJob("update_host", ["game": game.name, "serial": store.state.serial])
                }
            }
            Menu(text("Change the Driver", "Treiber wechseln")) {
                Button(text("Choose a Library (.so)…", "Bibliothek (.so) wählen …")) { choose(folder: false) }
                Button(text("Choose a Driver Folder…", "Treiberordner wählen …")) { choose(folder: true) }
                Divider()
                Button(text("The Driver of the Device", "Treiber des Geräts")) { change("system", name: text("the driver of the device", "den Treiber des Geräts")) }
            }
        } label: { Image(systemName: "ellipsis.circle") }
            .menuStyle(.borderlessButton).menuIndicator(.hidden).fixedSize()
            .help(text("Change the app on the device without porting again", "Die App auf dem Gerät ändern, ohne neu zu portieren"))
    }

    private func choose(folder: Bool) {
        if let url = choosePath(folders: folder, files: !folder, start: store.state.defaults["driver"]?.string) { change(url.path, name: url.lastPathComponent) }
    }

    private func change(_ driver: String, name: String) {
        if confirm(text("Use \(name) for \(game.title)?", "\(name) für \(game.title) verwenden?"),
                   text("The app on the device is changed and the game is stopped. Its save stays.", "Die App auf dem Gerät wird geändert und das Spiel beendet. Der Spielstand bleibt erhalten."),
                   button: text("Change", "Wechseln")) {
            store.startJob("change_driver", ["game": game.name, "serial": store.state.serial, "driver": driver])
        }
    }
}

// MARK: Job

/// Progress or result of the job of this game.
struct JobView: View {
    @EnvironmentObject private var store: Store
    let job: Job
    let game: Game?
    @Binding var showsOutput: Bool

    private var stage: Stage? { job.stages.last }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            switch job.status {
            case "running": running
            case "failed":
                Notice(symbol: "exclamationmark.triangle.fill", color: .red, title: text("\(stepName(job.step)): failed", "\(stepName(job.step)): fehlgeschlagen"),
                       message: explanation(of: job.reason) ?? job.error, detail: explanation(of: job.reason) == nil ? nil : job.error)
                HStack {
                    ReportButton(game: game)
                    if job.reason == "keys" || job.reason == "tools" { SettingsLink { Text(text("Settings…", "Einstellungen …")) } }
                    if job.reason == "signature", let game, job.step == .install {
                        Button(text("Uninstall the Old App and Install…", "Alte App deinstallieren und installieren …"), role: .destructive) { replace(game) }
                    }
                }
            case "cancelled":
                Notice(symbol: "stop.circle.fill", color: .secondary, title: text("Cancelled", "Abgebrochen"),
                       message: text("What is finished so far is kept for the next try.", "Was schon fertig ist, bleibt für den nächsten Versuch erhalten."))
            default:
                Notice(symbol: "checkmark.circle.fill", color: .green, title: text("Done in \(duration(job.seconds))", "Fertig nach \(duration(job.seconds))"), message: result)
            }
            DisclosureGroup(text("Details", "Details"), isExpanded: $showsOutput) {
                VStack(alignment: .leading, spacing: 10) {
                    if !job.stages.isEmpty { StageList(stages: job.stages) }
                    OutputView(lines: store.lines).frame(height: 240)
                }
                .padding(.top, 6)
            }
            .foregroundStyle(.secondary)
        }
    }

    private var running: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                Text(stage.map { stageName($0.name) } ?? stepName(job.step)).fontWeight(.medium)
                if let stage, stage.n > 0 { Text("\(stage.k)/\(stage.n)").foregroundStyle(.secondary).monospacedDigit() }
                Spacer()
                Text(time).foregroundStyle(.secondary).monospacedDigit()
            }
            if let fraction = job.progress.frac { ProgressView(value: min(max(fraction, 0), 1)) } else { ProgressView().progressViewStyle(.linear) }
            Text([stage?.step, count, job.progress.note].compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: " · "))
                .font(.caption).foregroundStyle(.secondary).lineLimit(1).truncationMode(.middle)
        }
    }

    private var count: String? {
        guard let done = job.progress.done else { return nil }
        if job.progress.unit == "B" { return fileSize(Int64(done)) + (job.progress.total.map { " / " + fileSize(Int64($0)) } ?? "") }
        return done.formatted(.number.precision(.fractionLength(0))) + (job.progress.total.map { " / " + $0.formatted(.number.precision(.fractionLength(0))) } ?? "")
    }

    private var time: String {
        if let eta = job.progress.eta, eta > 0 { return duration(job.stepSeconds) + text(", \(duration(eta)) left", ", noch \(duration(eta))") }
        let last = game?.seconds[job.step.rawValue].map { text(", last time \(duration(Double($0)))", ", zuletzt \(duration(Double($0)))") }
        return duration(job.stepSeconds) + (last ?? "")
    }

    private var result: String {
        switch job.steps.last {
        case .install: text("The game is on the device.", "Das Spiel ist auf dem Gerät.")
        case .port: text("The app is ready. Connect a device to install it.", "Die App ist fertig. Mit einem verbundenen Gerät kannst du sie installieren.")
        case .export: text("The save is on your Mac.", "Der Spielstand ist auf deinem Mac.")
        case .import: text("The save is in the game. The one it replaced is kept on the device.", "Der Spielstand ist im Spiel. Der ersetzte liegt als Sicherung auf dem Gerät.")
        case .host: text("The app on the device has the current engine.", "Die App auf dem Gerät hat die aktuelle Engine.")
        case .driver: text("The app on the device uses the chosen driver.", "Die App auf dem Gerät verwendet den gewählten Treiber.")
        case .tools: text("The tools are ready.", "Die Werkzeuge sind bereit.")
        default: ""
        }
    }

    private func replace(_ game: Game) {
        if confirm(text("Uninstall \(game.title) on the device?", "\(game.title) auf dem Gerät deinstallieren?"),
                   text("This deletes the save of the app on the device for good. nx2android cannot bring it back.",
                        "Dabei wird der Spielstand der App auf dem Gerät endgültig gelöscht. nx2android kann ihn nicht zurückholen."),
                   button: text("Delete the Save and Install", "Spielstand löschen und installieren"), destructive: true) {
            store.start([.install], of: game, replaceSigner: true)
        }
    }
}

private struct StageList: View {
    let stages: [Stage]

    var body: some View {
        Grid(alignment: .leading, horizontalSpacing: 10, verticalSpacing: 4) {
            ForEach(Array(stages.enumerated()), id: \.offset) { _, stage in
                GridRow {
                    Image(systemName: stage.state == "done" ? "checkmark" : stage.state == "failed" ? "xmark" : "arrow.right")
                        .foregroundStyle(stage.state == "done" ? Color.green : stage.state == "failed" ? .red : .accentColor)
                    Text(stageName(stage.name)).foregroundStyle(.primary)
                    Text(stage.summary).lineLimit(1).truncationMode(.tail).help(stage.summary)
                    Text(duration(stage.seconds)).monospacedDigit().gridColumnAlignment(.trailing)
                }
            }
        }
        .font(.callout)
    }
}

struct OutputView: View {
    let lines: [String]

    var body: some View {
        ScrollViewReader { reader in
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 1) {
                    ForEach(Array(lines.enumerated()), id: \.offset) { index, line in
                        Text(line.isEmpty ? " " : line).font(.system(size: 11, design: .monospaced)).id(index)
                            .foregroundStyle(line.contains("[RED] ") ? Color.red : .primary)
                            .frame(maxWidth: .infinity, alignment: .leading)
                    }
                }
                .textSelection(.enabled).padding(10)
            }
            .background(.background.secondary, in: RoundedRectangle(cornerRadius: 8))
            .onChange(of: lines.count, initial: true) { reader.scrollTo(lines.count - 1, anchor: .bottom) }
        }
    }
}

struct Notice: View {
    let symbol: String
    let color: Color
    let title: String
    let message: String
    var detail: String?

    var body: some View {
        HStack(alignment: .top, spacing: 12) {
            Image(systemName: symbol).foregroundStyle(color).font(.title2)
            VStack(alignment: .leading, spacing: 4) {
                Text(title).fontWeight(.semibold)
                if !message.isEmpty { Text(message).fixedSize(horizontal: false, vertical: true) }
                if let detail { Text(detail).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true) }
            }
            .textSelection(.enabled)
            Spacer(minLength: 0)
        }
        .padding(14)
        .background(color.opacity(0.1), in: RoundedRectangle(cornerRadius: 12))
    }
}

/// Collects everything that helps to find an error.
struct ReportButton: View {
    @EnvironmentObject private var store: Store
    let game: Game?

    var body: some View {
        Button { store.report(game) } label: {
            HStack(spacing: 6) {
                if store.isReporting { ProgressView().controlSize(.mini) }
                Text(text("Create an Error Report", "Fehlerbericht erstellen"))
            }
        }
        .disabled(store.isReporting)
        .help(text("Packs all logs of this game, also those on the device, into one file. It contains the serial number of the device: read it before you publish it.",
                   "Packt alle Protokolle zu diesem Spiel, auch die vom Gerät, in eine Datei. Sie enthält die Seriennummer des Geräts: Lies sie, bevor du sie veröffentlichst."))
    }
}

struct Card<Content: View>: View {
    let title: String
    @ViewBuilder let content: Content

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(title).fontWeight(.semibold)
            content
        }
        .padding(14)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(.background.secondary, in: RoundedRectangle(cornerRadius: 12))
        .overlay(RoundedRectangle(cornerRadius: 12).strokeBorder(Color(nsColor: .separatorColor)))
    }
}
