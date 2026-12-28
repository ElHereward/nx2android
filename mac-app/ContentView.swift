import SwiftUI

struct ContentView: View {
    @EnvironmentObject private var store: Store
    @Local private var isTargeted = false

    var body: some View {
        NavigationSplitView {
            Sidebar().navigationSplitViewColumnWidth(min: 240, ideal: 270, max: 380)
        } detail: {
            if let game = store.selected {
                GameView(game: game).id(game.name)
            } else if store.isLoaded {
                Welcome()
            } else {
                ProgressView()
            }
        }
        .navigationTitle("nx2android")
        .toolbar {
            ToolbarItem { DeviceMenu() }
            ToolbarItem {
                Button { chooseGame(store) } label: { Label(text("Add a game", "Spiel hinzufügen"), systemImage: "plus") }
                    .help(text("Add the NSP, NSZ, XCI, XCZ or NUP files of a game", "NSP-, NSZ-, XCI-, XCZ- oder NUP-Dateien eines Spiels hinzufügen"))
            }
        }
        .dropDestination(for: URL.self) { files, _ in
            store.open(files)
            return true
        } isTargeted: { isTargeted = $0 }
        .overlay {
            if isTargeted {
                RoundedRectangle(cornerRadius: 12).strokeBorder(Color.accentColor, lineWidth: 3).padding(4).allowsHitTesting(false)
            }
        }
        .sheet(item: $store.iconDraft) { IconEditor(draft: $0) }
        .alert(text("That did not work", "Das hat nicht geklappt"),
               isPresented: Binding(get: { store.problem != nil }, set: { if !$0 { store.problem = nil } })) {
            Button("OK") {}
        } message: {
            Text(store.problem ?? "")
        }
    }
}

struct Sidebar: View {
    @EnvironmentObject private var store: Store

    var body: some View {
        List(selection: $store.selection) {
            Section(text("Games", "Spiele")) {
                ForEach(store.state.games) { game in
                    HStack(spacing: 10) {
                        GameIcon(game: game, size: 38)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(game.title).fontWeight(.medium).lineLimit(1)
                            Text(status(of: game)).font(.caption).foregroundStyle(.secondary).lineLimit(1)
                        }
                    }
                    .padding(.vertical, 3)
                    .tag(game.name)
                    .contextMenu {
                        Button(text("Show in Finder", "Im Finder zeigen")) { NSWorkspace.shared.open(URL(fileURLWithPath: game.folder)) }
                    }
                }
            }
        }
        .safeAreaInset(edge: .bottom) {
            VStack(spacing: 10) {
                if !store.state.isReady { SetupHint() }
                Button { chooseGame(store) } label: {
                    VStack(spacing: 6) {
                        if store.isAdding { ProgressView().controlSize(.small) } else { Image(systemName: "square.and.arrow.down").font(.title2) }
                        Text(text("Drop the files of a game here", "Dateien eines Spiels hierher ziehen")).font(.caption).multilineTextAlignment(.center)
                    }
                    .foregroundStyle(.secondary)
                    .frame(maxWidth: .infinity).padding(14)
                    .background(RoundedRectangle(cornerRadius: 10).strokeBorder(.tertiary, style: StrokeStyle(lineWidth: 1, dash: [5, 4])))
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain).disabled(store.isAdding)
            }
            .padding(12)
        }
    }

    private func status(of game: Game) -> String {
        if let job = store.state.job, job.isRunning, job.game == game.name { return stepName(job.step) + " …" }
        if game.state == "reading" { return text("Reading the files", "Dateien werden gelesen") }
        if game.isInstalled { return text("On the device", "Auf dem Gerät") + (game.outdated == nil ? "" : text(", port again", ", neu portieren")) }
        if game.currentPort != nil { return game.outdated == nil ? text("App ready", "App fertig") : text("Port again", "Neu portieren") }
        if game.state == "error" { return text("Not readable", "Nicht lesbar") }
        return game.canPort ? text("Not ported yet", "Noch nicht portiert") : text("No profile yet", "Noch kein Profil")
    }
}

/// Shown while something is missing that every port needs.
struct SetupHint: View {
    var body: some View {
        SettingsLink {
            Label(text("Finish the setup", "Einrichtung abschließen"), systemImage: "exclamationmark.triangle.fill").frame(maxWidth: .infinity)
        }
        .tint(.orange).buttonStyle(.borderedProminent)
    }
}

private struct Welcome: View {
    @EnvironmentObject private var store: Store

    var body: some View {
        ContentUnavailableView {
            Label(text("Port your first game", "Portiere dein erstes Spiel"), systemImage: "gamecontroller")
        } description: {
            Text(text("Drop the NSP, NSZ, XCI or XCZ files of a game into this window, with its updates and DLC. A Switch 2 game comes as a NUP file.",
                      "Zieh die NSP-, NSZ-, XCI- oder XCZ-Dateien eines Spiels in dieses Fenster, mit Updates und DLC. Ein Switch-2-Spiel kommt als NUP-Datei."))
        } actions: {
            Button(text("Choose Files…", "Dateien auswählen …")) { chooseGame(store) }.buttonStyle(.borderedProminent)
        }
    }
}

private struct DeviceMenu: View {
    @EnvironmentObject private var store: Store

    var body: some View {
        Menu {
            ForEach(store.state.devices) { device in
                Button { store.choose(device) } label: {
                    DevicePicture(device: device, height: 22)
                    Text((device.serial == store.state.serial ? "✓ " : "") + "\(device.name) (\(device.serial))" + (device.isReady ? "" : " – " + stateName(device)))
                }
                .disabled(!device.isReady)
            }
            if store.state.devices.isEmpty {
                Text(text("Connect a device with USB and turn on USB debugging", "Schließe ein Gerät per USB an und schalte USB-Debugging ein"))
            }
        } label: {
            HStack(spacing: 6) {
                if let device = store.device { DevicePicture(device: device, height: 24) }
                Circle().fill(store.device == nil ? waiting == nil ? Color.secondary : .orange : .green).frame(width: 8, height: 8)
                Text(store.device?.name ?? waiting.map(stateName) ?? text("No device", "Kein Gerät"))
            }
            .padding(.horizontal, 4)
        }
    }

    /// A device that is connected but does not talk yet.
    private var waiting: Device? { store.state.devices.first { !$0.isReady } }

    private func stateName(_ device: Device) -> String {
        switch device.state {
        case "unauthorized": text("Confirm the message on the device", "Bestätige die Frage auf dem Gerät")
        case "offline": text("Device does not answer, plug it in again", "Gerät antwortet nicht, steck es neu an")
        default: device.state
        }
    }
}

/// The user's own picture of a known device, or a symbol.
struct DevicePicture: View {
    @EnvironmentObject private var store: Store
    let device: Device
    let height: CGFloat

    /// Menus show pictures in their own size, so it has to be the right one.
    private var picture: NSImage? {
        guard let name = device.picture, let picture = NSImage(contentsOfFile: store.state.pictures + "/\(name).png"), picture.size.height > 0 else { return nil }
        let scale = min(height / picture.size.height, height * 1.9 / picture.size.width)
        picture.size = NSSize(width: picture.size.width * scale, height: picture.size.height * scale)
        return picture
    }

    var body: some View {
        if let picture {
            Image(nsImage: picture).interpolation(.high)
        } else {
            Image(systemName: "gamecontroller").font(.system(size: height * 0.7))
        }
    }
}

struct GameIcon: View {
    @EnvironmentObject private var store: Store
    let game: Game
    let size: CGFloat

    var body: some View {
        Group {
            if let icon = store.icon(of: game) {
                Image(nsImage: icon).resizable().interpolation(.high).scaledToFit()
            } else {
                ZStack {
                    Rectangle().fill(.quaternary)
                    Image(systemName: game.state == "error" ? "questionmark" : "gamecontroller").font(.system(size: size * 0.42)).foregroundStyle(.secondary)
                }
            }
        }
        .frame(width: size, height: size)
        .clipShape(RoundedRectangle(cornerRadius: size * 0.22, style: .continuous))
    }
}

/// The games that have a profile.
struct SupportedGames: View {
    @EnvironmentObject private var store: Store
    @Local private var profiles: [Profile] = []
    @Local private var search = ""

    private var shown: [Profile] {
        profiles.filter { search.isEmpty || $0.name.localizedCaseInsensitiveContains(search) || $0.id.localizedCaseInsensitiveContains(search) }
    }

    var body: some View {
        List(shown) { profile in
            VStack(alignment: .leading, spacing: 2) {
                HStack {
                    Text(profile.name).fontWeight(.medium)
                    Spacer()
                    StatusBadge(status: profile.status)
                }
                Text([profile.switch2 ? "Switch 2" : "", profile.id, profile.tested].filter { !$0.isEmpty }.joined(separator: " · ")).font(.caption).foregroundStyle(.secondary).lineLimit(2)
            }
            .textSelection(.enabled).padding(.vertical, 2)
        }
        .searchable(text: $search)
        .navigationSubtitle(profiles.isEmpty ? "" : text("\(shown.count) games", "\(shown.count) Spiele"))
        .task {
            do {
                profiles = try await store.backend.ask([Profile].self, "profiles").sorted { $0.name.localizedStandardCompare($1.name) == .orderedAscending }
            } catch { store.problem = error.localizedDescription }
        }
    }
}

struct StatusBadge: View {
    let status: String

    var body: some View {
        let color: Color = status == "playable" ? .green : .orange
        Text(statusName(status)).font(.caption).fontWeight(.medium).foregroundStyle(color)
            .padding(.horizontal, 8).padding(.vertical, 2).background(color.opacity(0.15), in: Capsule())
    }
}
