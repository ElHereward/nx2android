import SwiftUI

private let languages = ["ja", "fr", "de", "it", "es", "nl", "pt", "ru", "ko", "zh-Hans", "zh-Hant"]

/// The options of the next port. An option without a choice keeps the default of porter, which the window names.
struct OptionsCard: View {
    @EnvironmentObject private var store: Store
    let game: Game
    @Local private var showsAdvanced = false  // not remembered: macOS would focus the first text field and scroll down to it

    private var isSwitch2: Bool { game.info?.switch2 ?? (game.currentPort?.titleID.hasPrefix("04") == true) }
    private var defaults: [String: OptionValue] { store.state.defaults }
    private var chosen: Int { game.options.keys.filter { $0 != "icon" && $0 != "experimental" }.count }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack {
                Text(text("Options", "Optionen")).fontWeight(.semibold)
                Spacer()
                if chosen > 0 {
                    Button(text("Reset to the Defaults", "Auf Standard zurücksetzen")) {
                        store.perform { try await store.backend.send("reset_options", ["game": game.name]) }
                    }
                    .controlSize(.small)
                }
            }
            Grid(alignment: .leadingFirstTextBaseline, horizontalSpacing: 16, verticalSpacing: 10) {
                common
            }
            DisclosureGroup(text("Advanced", "Erweitert"), isExpanded: $showsAdvanced) {
                Grid(alignment: .leadingFirstTextBaseline, horizontalSpacing: 16, verticalSpacing: 10) { advanced }
                    .frame(maxWidth: .infinity, alignment: .leading).padding(.top, 10)
            }
        }
        .padding(14)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(.background.secondary, in: RoundedRectangle(cornerRadius: 12))
        .overlay(RoundedRectangle(cornerRadius: 12).strokeBorder(Color(nsColor: .separatorColor)))
        .disabled(store.state.job?.isRunning == true && store.state.job?.game == game.name)
    }

    @ViewBuilder private var common: some View {
        row(text("Language", "Sprache")) {
            Picker("", selection: string("language")) {
                Text(standard(languageName(defaults["language"]?.string ?? ""))).tag("")
                Divider()
                Text(languageName("")).tag("en")
                ForEach(languages, id: \.self) { Text(languageName($0)).tag($0) }
                Divider()
                Text(languageName("system")).tag("system")
            }
            .labelsHidden().fixedSize()
        }
        row(text("Graphics driver", "Grafiktreiber")) {
            Menu(driverName) {
                Button(standard(name(ofDriver: defaults["driver"]?.string ?? ""))) { store.set("driver", nil, of: game) }
                Button(name(ofDriver: "system")) { store.set("driver", .string("system"), of: game) }
                Divider()
                Button(text("Choose a Library (.so)…", "Bibliothek (.so) wählen …")) { choose("driver", folders: false) }
                Button(text("Choose a Driver Folder…", "Treiberordner wählen …")) { choose("driver", folders: true) }
            }
            .fixedSize()
        }
        row(text("Controller buttons", "Controller-Tasten"), text("By label: the button labelled A is the A of the game.", "Nach Beschriftung: Die Taste mit dem A ist das A des Spiels.")) {
            choice("labels", on: text("By label", "Nach Beschriftung"), off: text("By position", "Nach Lage"))
        }
        row(text("Rumble", "Vibration")) { choice("rumble") }
        row(text("On-screen gamepad", "Gamepad auf dem Bildschirm")) { choice("overlay") }
        row(text("On-screen menu button", "Menütaste auf dem Bildschirm"),
            text("Without it, the Back gesture or the Home button of a controller opens the pause menu.", "Ohne sie öffnet die Zurück-Geste oder die Home-Taste eines Controllers das Pausenmenü.")) { choice("menuButton") }
        row("60 fps", text("Needs a frame-rate cap in the game's profile or an online patch for its version. Costs battery.",
                           "Braucht eine passende Einstellung im Profil des Spiels oder einen Online-Patch für seine Version. Kostet Akku.")) { toggle("fps60") }
        if !isSwitch2 { row("Mods") { mods } }
    }

    @ViewBuilder private var advanced: some View {
        row(text("App name", "Name der App")) { TextOption(game: game, option: "appName", prompt: game.info == nil ? game.title : game.currentPort?.title ?? game.title) }
        row(text("Package", "Paketname"), text("Another package is another app beside the first one, with its own save.", "Ein anderer Paketname ist eine zweite App neben der ersten, mit eigenem Spielstand.")) {
            TextOption(game: game, option: "package", prompt: game.info?.package ?? "")
        }
        if let versions = game.info?.versions, versions.count > 1 {
            row(text("Game version", "Spielversion")) {
                Picker("", selection: string("version")) {
                    Text(standard(game.info?.pack ?? "")).tag("")
                    ForEach(versions, id: \.self) { Text($0).tag($0) }
                }
                .labelsHidden().fixedSize()
            }
        }
        if !isSwitch2 {
            row(text("Game of a collection", "Spiel einer Sammlung"), text("1 for the first game of a bundle whose games start from a menu. Give each its own name and icon.",
                                                                    "1 für das erste Spiel einer Sammlung, deren Spiele aus einem Menü starten. Gib jedem einen eigenen Namen und ein eigenes Icon.")) {
                NumberOption(game: game, option: "program", range: 1...15, prompt: "–")
            }
        }
        if !isSwitch2 {
            row(text("Picture aspect", "Seitenverhältnis"), text("Only for a mod that makes the game draw a wider scene.", "Nur für eine Mod, die das Spiel breiter zeichnen lässt.")) {
                TextOption(game: game, option: "aspect", prompt: "21:9", width: 80)
            }
        }
        row(text("System font", "Systemschrift"), text("A .ttf with Chinese or Korean characters for games that use the font of the system.", "Eine .ttf mit chinesischen oder koreanischen Zeichen für Spiele, die die Systemschrift verwenden.")) {
            path("sharedFont", text("Font of the device", "Schrift des Geräts"))
        }
        row(text("Touch game", "Touch-Spiel"), text("Every touch goes to the game.", "Jede Berührung geht an das Spiel.")) { toggle("touch") }
        row(text("Performance overlay", "Leistungsanzeige")) { choice("fps") }
        row(text("Overlay details", "Umfang der Anzeige"), text("The FPS tab of the pause menu changes it while the game runs.", "Der Reiter „FPS“ im Pausenmenü ändert ihn, während das Spiel läuft.")) { overlayLevel }
        row(text("Docked mode", "TV-Modus")) { choice("docked") }
        row(text("One-step output", "Bildausgabe in einem Schritt"), text("Can save battery. The Power tab of the pause menu changes this and the next two while the game runs.",
                                                                         "Kann Akku sparen. Der Reiter „Power“ im Pausenmenü ändert dies und die nächsten zwei, während das Spiel läuft.")) { choice("power_output") }
        row(text("Skip unused buffers", "Unnötige Puffer auslassen"), text("Can save battery, only in games that say which buffers they need no more.", "Kann Akku sparen, nur in Spielen, die nicht mehr benötigte Puffer melden.")) { choice("power_buffers") }
        row(text("Sleep while waiting", "Beim Warten schlafen"), text("Can save battery at 30 fps.", "Kann bei 30 fps Akku sparen.")) { choice("power_waits") }
        row(text("Record drawing on its own thread", "Zeichnen in eigenem Thread"), text("Faster in busy scenes, costs more battery.", "Schneller in vollen Szenen, kostet mehr Akku.")) { toggle("mtReplay") }
        if !isSwitch2 {
            row(text("Prepare shaders", "Shader vorbereiten"), text("The first start with a driver takes some minutes, then new places stutter less. Not every game can do it; the log of the port says so.",
                                                                    "Der erste Start mit einem Treiber dauert einige Minuten, danach ruckeln neue Orte weniger. Nicht jedes Spiel kann das; das Protokoll der Portierung sagt es dann.")) { choice("prepareShaders") }
        }
        row(text("Game data on the device", "Spieldaten auf dem Gerät"), text("The SD card is slower to install. A folder must hold exactly the data of this version.",
                                                                       "Die Installation auf die SD-Karte dauert länger. Ein Ordner muss genau die Daten dieser Version enthalten.")) { DataPlace(game: game) }
        row(text("Version offset", "Versionszuschlag"), text("Raise it when the device refuses an older version.", "Erhöhe ihn, wenn das Gerät eine ältere Version ablehnt.")) {
            NumberOption(game: game, option: "vercode", range: 0...65535, prompt: "0")
        }
        row(text("Extra address space", "Zusätzlicher Adressraum"), text("Only when the log says “AllocateAddressRegion refused”.", "Nur wenn im Protokoll „AllocateAddressRegion refused“ steht.")) {
            NumberOption(game: game, option: "aliasHeadroom", range: 0...48, prompt: "auto", unit: "GB")
        }
        if !isSwitch2 {
            row(text("Extra stack space", "Zusätzlicher Stapelspeicher"), text("Only for a game that ends about a second after its start.", "Nur für ein Spiel, das etwa eine Sekunde nach dem Start endet.")) {
                NumberOption(game: game, option: "stackHeadroom", range: 0...8, prompt: "0", unit: "GB")
            }
        }
        row(text("Development build", "Entwicklungsversion")) { toggle("debug") }
    }

    // MARK: Rows

    private func row<Field: View>(_ title: String, _ help: String? = nil, @ViewBuilder field: () -> Field) -> some View {
        GridRow {
            Text(title).foregroundStyle(.secondary).multilineTextAlignment(.trailing).frame(width: 200, alignment: .trailing)  // both grids in line
            VStack(alignment: .leading, spacing: 2) {
                field()
                if let help { Text(help).font(.caption).foregroundStyle(.tertiary).fixedSize(horizontal: false, vertical: true) }
            }
        }
    }

    private func standard(_ value: String) -> String { value.isEmpty ? text("Default", "Standard") : text("Default (\(value))", "Standard (\(value))") }

    private func string(_ option: String) -> Binding<String> {
        Binding(get: { game.options[option]?.string ?? "" }, set: { store.set(option, $0.isEmpty ? nil : .string($0), of: game) })
    }

    /// On, off, or what porter and the profile of the game say.
    private func choice(_ option: String, on: String = text("On", "An"), off: String = text("Off", "Aus")) -> some View {
        let standardValue = defaults[option]?.bool
        return Picker("", selection: Binding(get: { game.options[option]?.bool.map { $0 ? 1 : 0 } ?? -1 },
                                             set: { store.set(option, $0 < 0 ? nil : .bool($0 == 1), of: game) })) {
            Text(standard(standardValue.map { $0 ? on : off } ?? "")).tag(-1)
            Text(on).tag(1)
            Text(off).tag(0)
        }
        .labelsHidden().fixedSize()
    }

    private static let levels = [text("FPS only", "Nur FPS"), text("Compact", "Kompakt"), text("One line", "Eine Zeile"), text("Medium", "Mittel"), text("Full", "Alles")]
    private var overlayLevel: some View {   // fps_level, 1 to 5; Compact is the app's own default
        let standardLevel = min(max(defaults["fps_level"]?.int ?? 2, 1), 5)
        return Picker("", selection: Binding(get: { game.options["fps_level"]?.int ?? 0 }, set: { store.set("fps_level", $0 == 0 ? nil : .int($0), of: game) })) {
            Text(standard(Self.levels[standardLevel - 1])).tag(0)
            ForEach(1..<6) { Text(Self.levels[$0 - 1]).tag($0) }
        }
        .labelsHidden().fixedSize()
    }

    private func toggle(_ option: String) -> some View {
        Toggle("", isOn: Binding(get: { game.options[option]?.bool ?? false }, set: { store.set(option, $0 ? .bool(true) : nil, of: game) }))
            .labelsHidden().toggleStyle(.switch).controlSize(.small)
    }

    private func path(_ option: String, _ empty: String) -> some View {
        HStack {
            Text(game.options[option]?.string.map { ($0 as NSString).lastPathComponent } ?? empty).lineLimit(1).truncationMode(.middle)
            Button(text("Choose…", "Wählen …")) { choose(option, folders: false) }
            if game.options[option] != nil { RemoveButton { store.set(option, nil, of: game) } }
        }
        .controlSize(.small)
    }

    private func choose(_ option: String, folders: Bool) {
        if let url = choosePath(folders: folders, files: !folders) { store.set(option, .string(url.path), of: game) }
    }

    private var driverName: String {
        game.options["driver"]?.string.map(name(ofDriver:)) ?? standard(name(ofDriver: defaults["driver"]?.string ?? ""))
    }

    private func name(ofDriver path: String) -> String {
        path.isEmpty ? "" : path == "system" ? text("Driver of the device", "Treiber des Geräts") : (path as NSString).lastPathComponent
    }

    @ViewBuilder private var mods: some View {
        let paths = game.options["mods"]?.list ?? []
        VStack(alignment: .leading, spacing: 4) {
            ForEach(Array(paths.enumerated()), id: \.offset) { index, path in
                HStack {
                    Image(systemName: "puzzlepiece.extension").foregroundStyle(.secondary)
                    Text((path as NSString).lastPathComponent).lineLimit(1).truncationMode(.middle).help(path)
                    RemoveButton { store.set("mods", .list(paths.enumerated().filter { $0.offset != index }.map(\.element)), of: game) }
                }
            }
            Button(text("Add…", "Hinzufügen …")) {
                if let url = choosePath(folders: true, files: true, start: game.folder, message: text("Choose the folder of a mod, a .zip, an .ips or a .pchtxt", "Wähle den Ordner einer Mod, eine .zip, .ips oder .pchtxt")) {
                    store.set("mods", .list(paths + [url.path]), of: game)
                }
            }
            .controlSize(.small)
        }
    }
}

private struct RemoveButton: View {
    let action: () -> Void
    var body: some View {
        Button(action: action) { Image(systemName: "minus.circle.fill") }.buttonStyle(.borderless).foregroundStyle(.secondary).help(text("Remove", "Entfernen"))
    }
}

/// A text that is saved when the field is left or with Return, not with each letter.
private struct TextOption: View {
    @EnvironmentObject private var store: Store
    let game: Game
    let option: String
    let prompt: String
    var width: CGFloat = 260
    @Local private var draft = ""
    @FocusState private var isFocused: Bool

    private var saved: String { game.options[option]?.string ?? "" }

    var body: some View {
        TextField("", text: $draft, prompt: Text(prompt)).labelsHidden().textFieldStyle(.roundedBorder).frame(width: width).focused($isFocused)
            .onAppear { draft = saved }
            .onSubmit(save)
            .onChange(of: isFocused) { if !isFocused { save() } }
            .onChange(of: saved) { if !isFocused { draft = saved } }
    }

    private func save() {
        let new = draft.trimmingCharacters(in: .whitespaces)
        if new != saved { store.set(option, new.isEmpty ? nil : .string(new), of: game) }
    }
}

private struct NumberOption: View {
    @EnvironmentObject private var store: Store
    let game: Game
    let option: String
    let range: ClosedRange<Int>
    let prompt: String
    var unit = ""
    @Local private var draft = ""
    @FocusState private var isFocused: Bool

    private var saved: String { game.options[option]?.int.map(String.init) ?? "" }

    var body: some View {
        HStack(spacing: 6) {
            TextField("", text: $draft, prompt: Text(prompt)).labelsHidden().textFieldStyle(.roundedBorder).frame(width: 70).focused($isFocused)
            Text(unit).foregroundStyle(.secondary)
        }
        .onAppear { draft = saved }
        .onSubmit(save)
        .onChange(of: isFocused) { if !isFocused { save() } }
        .onChange(of: saved) { if !isFocused { draft = saved } }
        .help("\(range.lowerBound)–\(range.upperBound) \(unit)")
    }

    private func save() {
        let new = draft.trimmingCharacters(in: .whitespaces)
        guard new != saved else { return }
        if new.isEmpty {
            store.set(option, nil, of: game)
        } else if let number = Int(new), range.contains(number) {
            store.set(option, .int(number), of: game)
        } else {
            draft = saved
            NSSound.beep()
        }
    }
}

/// Where the app reads the big game files from.
private struct DataPlace: View {
    @EnvironmentObject private var store: Store
    let game: Game

    private var place: String { game.options["romfsAt"]?.string ?? "" }
    private var isFolder: Bool { place.hasPrefix("/") }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Picker("", selection: Binding(get: { isFolder ? "folder" : place }, set: { new in
                store.set("romfsAt", new.isEmpty ? nil : .string(new == "folder" ? "/sdcard/Games/" : new), of: game)
            })) {
                Text(text("As before", "Wie bisher")).tag("")
                Text(text("In the app", "In der App")).tag("app")
                if game.info?.switch2 != true || place == "sd" { Text(text("On the SD card", "Auf der SD-Karte")).tag("sd") }
                Text(text("In a folder of the device", "In einem Ordner des Geräts")).tag("folder")
            }
            .labelsHidden().fixedSize()
            if isFolder {
                TextOption(game: game, option: "romfsAt", prompt: "/sdcard/Games/…/romfs")
                Toggle(text("Copy the data there first", "Die Daten zuerst dorthin kopieren"), isOn: Binding(
                    get: { game.options["romfsPush"]?.bool ?? false }, set: { store.set("romfsPush", $0 ? .bool(true) : nil, of: game) })).controlSize(.small)
            }
        }
    }
}
