import SwiftUI
import UniformTypeIdentifiers

/// The saves of a game in the app on the device: copy them to the Mac, put one into the game.
struct SavesCard: View {
    @EnvironmentObject private var store: Store
    let game: Game
    @Local private var saves: [Save]?
    @Local private var problem: String?
    @Local private var showsAll = false

    /// Asked again when the game, the device or a job of the game changes.
    private var question: String { "\(game.isInstalled) \(store.state.serial ?? "") \(store.isBusy)" }

    var body: some View {
        Card(title: text("Saves", "Spielstände")) {
            if !game.isInstalled {
                Text(text("Install the game to see its saves here.", "Installiere das Spiel, um hier seine Spielstände zu sehen.")).foregroundStyle(.secondary).font(.callout)
            } else {
                list
                HStack {
                    Button(text("Export…", "Sichern …")) { export() }
                        .help(text("Copy the current save of the game to your Mac", "Den aktuellen Spielstand auf den Mac kopieren"))
                    Button(text("Import…", "Einspielen …")) { importSave() }
                        .help(text("Put a .zip or a save folder into the game", "Eine .zip oder einen Spielstandordner in das Spiel übernehmen"))
                }
                .disabled(store.isBusy)
            }
        }
        .task(id: question) { await load() }
    }

    @ViewBuilder private var list: some View {
        if let problem {
            Text(problem).foregroundStyle(.secondary).font(.callout)
        } else if let saves {
            if saves.isEmpty {
                Text(text("No copies on the device yet.", "Noch keine Kopien auf dem Gerät.")).foregroundStyle(.secondary).font(.callout)
            }
            VStack(spacing: 4) {
                ForEach(showsAll ? saves : Array(saves.prefix(3))) { save in
                    HStack {
                        Text(Date(timeIntervalSince1970: save.time), format: Date.FormatStyle(date: .abbreviated, time: .shortened).locale(appLocale)).help(save.name)
                        if save.name.contains("before-import") { Text(text("Backup", "Sicherung")).font(.caption).foregroundStyle(.secondary) }
                        Spacer()
                        Text(fileSize(save.bytes)).foregroundStyle(.secondary).monospacedDigit()
                        Button { export(save) } label: { Image(systemName: "arrow.down.circle") }
                            .buttonStyle(.borderless).disabled(store.isBusy).help(text("Copy this one to your Mac", "Diesen auf den Mac kopieren"))
                    }
                }
            }
            .font(.callout)
            if saves.count > 3 {
                Button(showsAll ? text("Show Fewer", "Weniger zeigen") : text("Show All \(saves.count)", "Alle \(saves.count) zeigen")) { showsAll.toggle() }.buttonStyle(.link).font(.callout)
            }
        } else {
            ProgressView().controlSize(.small)
        }
    }

    private func load() async {
        guard game.isInstalled, let serial = store.state.serial, !store.isBusy else { return }
        do {
            saves = try await store.backend.ask([Save].self, "saves", ["game": game.name, "serial": serial])
            problem = nil
        } catch {
            problem = error.localizedDescription
        }
    }

    private func export(_ save: Save? = nil) {
        let backups = URL(fileURLWithPath: game.folder).appending(path: "save-backup")
        let start = FileManager.default.fileExists(atPath: backups.path) ? backups.path : game.folder
        guard let folder = choosePath(folders: true, start: start, prompt: text("Save Here", "Hier sichern"),
                                      message: save == nil ? text("The game on the device is stopped to copy its save.", "Das Spiel auf dem Gerät wird beendet, um seinen Spielstand zu kopieren.") : nil) else { return }
        store.startJob("export_save", ["game": game.name, "serial": store.state.serial, "folder": folder.path, "name": save?.name ?? ""])
    }

    private func importSave() {
        guard let source = choosePath(folders: true, files: true, start: game.folder, prompt: text("Choose", "Wählen"),
                                      message: text("Choose a .zip or a save folder", "Wähle eine .zip oder einen Spielstandordner")) else { return }
        if confirm(text("Put “\(source.lastPathComponent)” into \(game.title)?", "„\(source.lastPathComponent)“ in \(game.title) einspielen?"),
                   text("It replaces the save of the game on the device. The game is stopped, and a backup of the current save stays on the device.",
                        "Er ersetzt den Spielstand des Spiels auf dem Gerät. Das Spiel wird beendet, und eine Sicherung des jetzigen Spielstands bleibt auf dem Gerät."),
                   button: text("Import", "Einspielen")) {
            store.startJob("import_save", ["game": game.name, "serial": store.state.serial, "source": source.path])
        }
    }
}
