import SwiftUI

/// Shows the pictures that SteamGridDB, GOG and Steam have of a game.
struct PictureSearch: View {
    @EnvironmentObject private var store: Store
    @Environment(\.dismiss) private var dismiss
    let game: Game
    @Local private var title: String
    @Local private var pictures: [FoundPicture]?
    @Local private var problem: String?
    @Local private var searched = ""

    init(game: Game) {
        self.game = game
        _title = State(initialValue: game.title)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text(text("Pictures of \(game.title)", "Bilder zu \(game.title)")).font(.title2).fontWeight(.semibold)
            HStack {
                TextField(text("Title", "Titel"), text: $title).textFieldStyle(.roundedBorder).onSubmit { searched = title }
                Button(text("Search", "Suchen")) { searched = title }.disabled(title.isEmpty)
            }
            Group {
                if let problem {
                    ContentUnavailableView(text("The search failed", "Die Suche ist fehlgeschlagen"), systemImage: "wifi.exclamationmark", description: Text(problem))
                } else if let pictures, pictures.isEmpty {
                    ContentUnavailableView(text("No pictures found", "Keine Bilder gefunden"), systemImage: "photo",
                                           description: Text(text("Try a shorter title, or choose a picture from your Mac.", "Versuche einen kürzeren Titel oder wähle ein Bild von deinem Mac.")))
                } else if let pictures {
                    ScrollView {
                        LazyVGrid(columns: [GridItem(.adaptive(minimum: 190), spacing: 14)], spacing: 14) { ForEach(pictures) { button($0) } }
                    }
                } else {
                    ProgressView(text("Searching", "Wird gesucht")).frame(maxWidth: .infinity, maxHeight: .infinity)
                }
            }
            .frame(width: 640, height: 420)
            HStack {
                if !store.state.hasKey {
                    Text(text("With a free key of SteamGridDB, there are more pictures.", "Mit einem kostenlosen Schlüssel von SteamGridDB gibt es mehr Bilder.")).foregroundStyle(.secondary)
                    SettingsLink { Text(text("Enter a Key", "Schlüssel eintragen")) }
                }
                Spacer()
                Button(text("Close", "Schließen")) { dismiss() }.keyboardShortcut(.cancelAction)
            }
        }
        .padding(24)
        .task(id: "\(store.state.hasKey) \(searched)") { await search() }
    }

    private func button(_ picture: FoundPicture) -> some View {
        Button {
            dismiss()
            // Two sheets cannot be open at once.
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { store.openPicture(URL(fileURLWithPath: picture.path), for: game, square: picture.square) }
        } label: {
            VStack(spacing: 6) {
                if let image = NSImage(contentsOfFile: picture.path) {
                    Image(nsImage: image).resizable().scaledToFit().frame(height: 140).clipShape(RoundedRectangle(cornerRadius: 8))
                }
                Text(picture.store).font(.caption).foregroundStyle(.secondary)
            }
            .frame(maxWidth: .infinity).padding(8)
            .background(.background.secondary, in: RoundedRectangle(cornerRadius: 10))
        }
        .buttonStyle(.plain).help(picture.title)
    }

    private func search() async {
        pictures = nil
        problem = nil
        do {
            let found = try await store.backend.ask([FoundPicture].self, "find_pictures", ["title": searched.isEmpty ? title : searched])
            if !Task.isCancelled { pictures = found }
        } catch {
            if !Task.isCancelled { problem = error.localizedDescription }
        }
    }
}
