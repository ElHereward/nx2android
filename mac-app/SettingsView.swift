import SwiftUI

struct SettingsView: View {
    var body: some View {
        TabView {
            ToolsSettings().tabItem { Label(text("Setup", "Einrichtung"), systemImage: "wrench.and.screwdriver") }
            PortSettings().tabItem { Label(text("Defaults", "Standard"), systemImage: "slider.horizontal.3") }
            PictureSettings().tabItem { Label("SteamGridDB", systemImage: "photo") }
        }
        .frame(width: 620, height: 560)
    }
}

/// One saved setting of porter, with a hint when porter.local.json has another value that wins.
private struct SettingRow<Field: View>: View {
    let title: String
    let local: String?
    @ViewBuilder let field: Field

    var body: some View {
        LabeledContent(title) {
            VStack(alignment: .trailing, spacing: 2) {
                if let local {
                    Text(local).foregroundStyle(.secondary).lineLimit(1).truncationMode(.middle).textSelection(.enabled)
                    Text(text("from porter.local.json", "aus porter.local.json")).font(.caption).foregroundStyle(.tertiary)
                } else {
                    field
                }
            }
        }
    }
}

@MainActor
private final class ConfigurationModel: ObservableObject {
    @Published var values = Configuration()

    func load(_ store: Store) async {
        do { values = try await store.backend.ask(Configuration.self, "config") } catch { store.problem = error.localizedDescription }
    }

    func set(_ name: String, _ value: String, _ store: Store) {
        values.own[name] = value
        store.perform { [self] in
            try await store.backend.send("set_config", ["name": name, "value": value])
            await load(store)
        }
    }
}

private struct ToolsSettings: View {
    @EnvironmentObject private var store: Store
    @StateObject private var configuration = ConfigurationModel()
    @Local private var isAsking = false
    @Local private var showsOutput = false

    private var job: Job? { store.state.job.flatMap { $0.steps == [.tools] ? $0 : nil } }

    var body: some View {
        Form {
            Section(text("What a port needs", "Was eine Portierung braucht")) {
                if let rows = store.state.setup {
                    ForEach(rows) { row in
                        HStack(alignment: .firstTextBaseline) {
                            Image(systemName: row.ok ? "checkmark.circle.fill" : row.required ? "xmark.circle.fill" : "minus.circle.fill")
                                .foregroundStyle(row.ok ? Color.green : row.required ? .red : .orange)
                            VStack(alignment: .leading, spacing: 1) {
                                Text(row.name)
                                Text(row.ok || row.fix.isEmpty ? row.detail : row.detail + "\n" + row.fix).font(.caption).foregroundStyle(.secondary).textSelection(.enabled)
                            }
                        }
                    }
                } else if store.state.setupError.isEmpty {
                    ProgressView().controlSize(.small)
                } else {
                    Text(store.state.setupError).foregroundStyle(.red)
                }
                HStack {
                    Button(text("Check Again", "Erneut prüfen")) { store.perform { try await store.backend.send("check_setup") } }
                    Spacer()
                    if isAsking { ProgressView().controlSize(.small) }
                    Button(text("Download Missing Tools…", "Fehlende Werkzeuge laden …")) { download() }.disabled(isAsking || store.isBusy)
                }
                if let job {
                    JobView(job: job, game: nil, showsOutput: $showsOutput)
                    if job.isRunning { Button(text("Cancel", "Abbrechen")) { store.cancel() } }
                }
            }
            Section(text("Paths", "Pfade")) {
                path("keys", "prod.keys", folder: false)
                path("ndk", "Android NDK", folder: true)
                path("dotnet", ".NET (dotnet)", folder: false)
                path("adb", "adb", folder: false)
                path("firmware", text("Firmware folder", "Firmware-Ordner"), folder: true)
            }
        }
        .formStyle(.grouped)
        .task { await configuration.load(store) }
    }

    private func path(_ name: String, _ title: String, folder: Bool) -> some View {
        SettingRow(title: title, local: configuration.values.local[name]) {
            HStack {
                let value = configuration.values.own[name] ?? ""
                Text(value.isEmpty ? text("Found automatically", "Wird selbst gefunden") : value).foregroundStyle(.secondary).lineLimit(1).truncationMode(.middle).help(value)
                Button(text("Choose…", "Wählen …")) {
                    if let url = choosePath(folders: folder, files: !folder, start: value.isEmpty ? nil : (value as NSString).deletingLastPathComponent) { configuration.set(name, url.path, store) }
                }
                if !value.isEmpty {
                    Button { configuration.set(name, "", store) } label: { Image(systemName: "minus.circle.fill") }.buttonStyle(.borderless).foregroundStyle(.secondary)
                        .help(text("Remove", "Entfernen"))
                }
            }
        }
    }

    /// The tools come from their makers under their own licenses, so the user sees both before anything is loaded.
    private func download() {
        isAsking = true
        store.perform {
            defer { isAsking = false }
            let tools = try await store.backend.ask([ToolDownload].self, "tool_downloads")
            guard !tools.isEmpty else {
                store.problem = text("Nothing to download: every tool is there.", "Es gibt nichts zu laden: Alle Werkzeuge sind da.")
                return
            }
            let list = tools.map { "\($0.name) \($0.version), \(fileSize($0.size)), \(URL(string: $0.url)?.host() ?? $0.url)\n\($0.license)" }.joined(separator: "\n\n")
            if confirm(text("Download these tools?", "Diese Werkzeuge laden?"),
                       list + "\n\n" + text("They come from their makers. By downloading them you accept their licenses.", "Sie kommen von ihren Herstellern. Mit dem Laden akzeptierst du deren Lizenzen."),
                       button: text("Download", "Laden")) { store.startJob("download_tools") }
        }
    }
}

/// The defaults of every port, saved in porter's config.json.
private struct PortSettings: View {
    @EnvironmentObject private var store: Store
    @StateObject private var configuration = ConfigurationModel()

    var body: some View {
        Form {
            Section {
                SettingRow(title: text("Language", "Sprache"), local: local("language", languageName)) {
                    Picker("", selection: value("language")) {
                        ForEach(["", "ja", "fr", "de", "it", "es", "nl", "pt", "ru", "ko", "zh-Hans", "zh-Hant", "system"], id: \.self) { Text(languageName($0)).tag($0) }
                    }
                    .labelsHidden().fixedSize()
                }
                SettingRow(title: text("Graphics driver", "Grafiktreiber"), local: local("vulkan_driver") { ($0 as NSString).lastPathComponent }) {
                    HStack {
                        let driver = configuration.values.own["vulkan_driver"] ?? ""
                        Text(driver.isEmpty ? text("As the profile says", "Wie im Profil") : driver == "system" ? text("Driver of the device", "Treiber des Geräts") : (driver as NSString).lastPathComponent)
                            .foregroundStyle(.secondary).help(driver)
                        Button(text("Choose…", "Wählen …")) { if let url = choosePath(folders: true, files: true) { configuration.set("vulkan_driver", url.path, store) } }
                        if !driver.isEmpty {
                            Button { configuration.set("vulkan_driver", "", store) } label: { Image(systemName: "minus.circle.fill") }.buttonStyle(.borderless).foregroundStyle(.secondary)
                        }
                    }
                }
                SettingRow(title: text("On-screen menu button", "Menütaste auf dem Bildschirm"), local: local("menu_button") { $0 == "off" ? text("Off", "Aus") : text("On", "An") }) {
                    Toggle("", isOn: Binding(get: { configuration.values.own["menu_button"] != "off" }, set: { configuration.set("menu_button", $0 ? "" : "off", store) })).labelsHidden()
                }
                pause("labels", text("Controller buttons by label", "Controller-Tasten nach Beschriftung"))
                pause("rumble", text("Rumble", "Vibration"))
                pause("overlay", text("On-screen gamepad", "Gamepad auf dem Bildschirm"))
            } header: {
                Text(text("For every game without a choice of its own", "Für jedes Spiel ohne eigene Auswahl"))
            } footer: {
                if !configuration.values.local.isEmpty {
                    Text(text("Values from porter.local.json win over the ones saved here. Change them in that file.", "Werte aus porter.local.json gelten vor den hier gespeicherten. Ändere sie in dieser Datei."))
                        .font(.caption).foregroundStyle(.secondary)
                }
            }
        }
        .formStyle(.grouped)
        .task { await configuration.load(store) }
    }

    private func local(_ name: String, _ shown: (String) -> String) -> String? { configuration.values.local[name].map(shown) }

    private func value(_ name: String) -> Binding<String> {
        Binding(get: { configuration.values.own[name] ?? "" }, set: { configuration.set(name, $0, store) })
    }

    /// `settings` is one text of name=value words.
    private func words(_ text: String) -> [(String, String)] {
        text.split(separator: " ").compactMap { word in
            let parts = word.split(separator: "=", maxSplits: 1)
            return parts.count == 2 ? (String(parts[0]), String(parts[1])) : nil
        }
    }

    private func pause(_ name: String, _ title: String) -> some View {
        let shown = { (value: String?) in value.map { $0 == "1" ? text("On", "An") : text("Off", "Aus") } ?? text("As the profile says", "Wie im Profil") }
        let own = configuration.values.own["settings"] ?? ""
        return SettingRow(title: title, local: configuration.values.local["settings"].map { all in shown(words(all).last { $0.0 == name }?.1) }) {
            Picker("", selection: Binding(get: { words(own).last { $0.0 == name }?.1 ?? "" }, set: { new in
                let others = words(own).filter { $0.0 != name }
                configuration.set("settings", (others + (new.isEmpty ? [] : [(name, new)])).map { "\($0.0)=\($0.1)" }.joined(separator: " "), store)
            })) {
                Text(shown(nil)).tag("")
                Text(shown("1")).tag("1")
                Text(shown("0")).tag("0")
            }
            .labelsHidden().fixedSize()
        }
    }
}

private struct PictureSettings: View {
    @EnvironmentObject private var store: Store
    @Local private var key = ""
    @Local private var isSaving = false
    @Local private var problem: String?

    var body: some View {
        Form {
            Section {
                SecureField(text("Key", "Schlüssel"), text: $key, prompt: Text(store.state.hasKey ? text("A key is saved", "Ein Schlüssel ist gespeichert") : "")).onSubmit { save(key) }
                if let problem { Text(problem).foregroundStyle(.red) }
                HStack {
                    Link(text("Get a Key", "Schlüssel holen"), destination: URL(string: "https://www.steamgriddb.com/profile/preferences/api")!)
                    Spacer()
                    if isSaving { ProgressView().controlSize(.small) }
                    if store.state.hasKey { Button(text("Remove", "Entfernen")) { save("") } }
                    Button(text("Save", "Speichern")) { save(key) }.disabled(key.isEmpty || isSaving)
                }
            } footer: {
                Text(text("The key is free. Without one, the search finds pictures only on GOG and Steam. It is kept in a file that only you can read.",
                          "Der Schlüssel ist kostenlos. Ohne ihn findet die Suche Bilder nur bei GOG und Steam. Er liegt in einer Datei, die nur du lesen kannst."))
                    .font(.callout).foregroundStyle(.secondary)
            }
        }
        .formStyle(.grouped)
    }

    private func save(_ new: String) {
        isSaving = true
        problem = nil
        Task {
            do {
                try await store.backend.send("set_key", ["key": new])
                key = ""
            } catch {
                problem = error.localizedDescription
            }
            isSaving = false
            await store.refresh()
        }
    }
}
