import ImageIO
import SwiftUI
import UniformTypeIdentifiers

struct IconDraft: Identifiable {
    let id = UUID()
    let game: Game
    let picture: CGImage
    /// Left, top and side of the square to propose
    var square: [Int]?
}

/// Load any kind of picture upright and with at most 2048 pixels.
func loadPicture(_ file: URL) -> CGImage? {
    guard let source = CGImageSourceCreateWithURL(file as CFURL, nil) else { return nil }
    return CGImageSourceCreateThumbnailAtIndex(source, 0, [
        kCGImageSourceCreateThumbnailFromImageAlways: true, kCGImageSourceCreateThumbnailWithTransform: true,
        kCGImageSourceThumbnailMaxPixelSize: 2048] as CFDictionary)
}

private func writePNG(_ picture: CGImage, to file: URL) -> Bool {
    guard let out = CGImageDestinationCreateWithURL(file as CFURL, UTType.png.identifier as CFString, 1, nil) else { return false }
    CGImageDestinationAddImage(out, picture, nil)
    return CGImageDestinationFinalize(out)
}

/// The shapes in which launchers show an icon.
struct IconShapes: View {
    let picture: NSImage
    let size: CGFloat

    var body: some View {
        HStack(spacing: 10) {
            shape.clipShape(Circle())
            shape.clipShape(RoundedRectangle(cornerRadius: size * 0.22, style: .continuous))
        }
    }

    private var shape: some View { Image(nsImage: picture).resizable().interpolation(.high).frame(width: size, height: size) }
}

struct IconCard: View {
    @EnvironmentObject private var store: Store
    let game: Game
    @Local private var showsSearch = false

    var body: some View {
        Card(title: "Icon") {
            HStack(alignment: .top, spacing: 14) {
                if let icon = store.icon(of: game) { IconShapes(picture: icon, size: 56) }
                VStack(alignment: .leading, spacing: 8) {
                    Button(text("Search Online…", "Online suchen …")) { showsSearch = true }
                    Button(text("Choose a Picture…", "Bild auswählen …")) {
                        let panel = NSOpenPanel()
                        panel.allowedContentTypes = [.image]
                        if panel.runModal() == .OK, let file = panel.url { store.openPicture(file, for: game) }
                    }
                    if game.options["icon"] != nil {
                        Button(text("Use the Icon of the Game", "Icon des Spiels verwenden")) { store.perform { try await store.backend.send("set_icon", ["game": game.name]) } }
                    }
                }
            }
            if game.options["icon"] == nil {
                Text(text("The game brings its own icon. Games of a collection need one each.", "Das Spiel bringt sein eigenes Icon mit. Spiele einer Sammlung brauchen je ein eigenes."))
                    .font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
        }
        .sheet(isPresented: $showsSearch) { PictureSearch(game: game) }
    }
}

/// Choose the square of a picture that becomes the icon.
struct IconEditor: View {
    @EnvironmentObject private var store: Store
    @Environment(\.dismiss) private var dismiss
    let draft: IconDraft
    @Local private var side: CGFloat  // of the square, in pixels like its position
    @Local private var origin: CGPoint
    @Local private var dragStart: CGPoint?
    @Local private var isSaving = false
    @Local private var problem: String?

    private static let area: CGFloat = 420
    private var width: CGFloat { CGFloat(draft.picture.width) }
    private var height: CGFloat { CGFloat(draft.picture.height) }
    private var scale: CGFloat { Self.area / max(width, height) }

    init(draft: IconDraft) {
        self.draft = draft
        let width = CGFloat(draft.picture.width), height = CGFloat(draft.picture.height), side = min(width, height)
        let square = draft.square.flatMap { $0.count == 3 ? $0.map { CGFloat($0) } : nil }
        _side = State(initialValue: square?[2] ?? side)
        _origin = State(initialValue: square.map { CGPoint(x: $0[0], y: $0[1]) } ?? CGPoint(x: (width - side) / 2, y: (height - side) / 2))
    }

    private var part: CGRect {
        CGRect(x: origin.x.rounded(.down), y: origin.y.rounded(.down), width: side.rounded(.down), height: side.rounded(.down))
    }

    private var preview: NSImage? { draft.picture.cropping(to: part).map { NSImage(cgImage: $0, size: part.size) } }

    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            Text(text("Icon of \(draft.game.title)", "Icon von \(draft.game.title)")).font(.title2).fontWeight(.semibold)
            HStack(alignment: .top, spacing: 28) {
                cropper
                VStack(alignment: .leading, spacing: 16) {
                    Text(text("Preview", "Vorschau")).fontWeight(.semibold)
                    if let preview {
                        IconShapes(picture: preview, size: 96)
                        IconShapes(picture: preview, size: 40)
                    }
                    Text(text("Size of the part", "Größe des Ausschnitts")).fontWeight(.semibold)
                    Slider(value: Binding(get: { side }, set: resize), in: min(width, height) * 0.1...min(width, height))
                    Text(text("Circles cut off the corners, so nothing important should be there.", "Kreise schneiden die Ecken ab, dort sollte also nichts Wichtiges sein."))
                        .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                    if let problem { Text(problem).foregroundStyle(.red).font(.callout).fixedSize(horizontal: false, vertical: true) }
                }
                .frame(width: 210, alignment: .leading)
            }
            HStack {
                Text(text("Port and install the game again to see it on the device.", "Portiere und installiere das Spiel noch einmal, um es auf dem Gerät zu sehen.")).foregroundStyle(.secondary)
                Spacer()
                if isSaving { ProgressView().controlSize(.small) }
                Button(text("Cancel", "Abbrechen")) { dismiss() }.keyboardShortcut(.cancelAction)
                Button(text("Use as Icon", "Als Icon verwenden")) { save() }.keyboardShortcut(.defaultAction).disabled(isSaving)
            }
        }
        .padding(24).frame(width: 720)
    }

    private var cropper: some View {
        let shown = CGRect(x: origin.x * scale, y: origin.y * scale, width: side * scale, height: side * scale)
        return ZStack(alignment: .topLeading) {
            Image(decorative: draft.picture, scale: 1).resizable().interpolation(.high)
            Path { path in
                path.addRect(CGRect(x: 0, y: 0, width: width * scale, height: height * scale))
                path.addRect(shown)
            }
            .fill(.black.opacity(0.55), style: FillStyle(eoFill: true))
            Path(ellipseIn: shown).stroke(.white.opacity(0.7), style: StrokeStyle(lineWidth: 1, dash: [4, 4]))
            Path(shown).stroke(.white, lineWidth: 2)
        }
        .frame(width: width * scale, height: height * scale)
        .background(.quaternary)
        .overlay(DragArea { moved, isFirst in
            if isFirst { dragStart = origin }
            guard let start = dragStart else { return }
            move(to: CGPoint(x: start.x + moved.width / scale, y: start.y + moved.height / scale))
        })
        .clipShape(RoundedRectangle(cornerRadius: 6))
        .frame(width: Self.area, height: min(Self.area, max(height * scale, 260)))
    }

    private func move(to point: CGPoint) {
        origin = CGPoint(x: min(max(point.x, 0), width - side), y: min(max(point.y, 0), height - side))
    }

    /// Keep the middle of the square where it is, as far as the picture allows.
    private func resize(to new: CGFloat) {
        let middle = CGPoint(x: origin.x + side / 2, y: origin.y + side / 2)
        side = new
        move(to: CGPoint(x: middle.x - new / 2, y: middle.y - new / 2))
    }

    private func save() {
        isSaving = true
        problem = nil
        Task {
            let file = FileManager.default.temporaryDirectory.appending(path: "nx2android-\(UUID().uuidString).png")
            defer { try? FileManager.default.removeItem(at: file) }
            do {
                guard writePNG(draft.picture, to: file) else { throw BackendError(message: "", reason: "picture") }
                try await store.backend.send("set_icon", ["game": draft.game.name, "picture": file.path, "part": [Int(part.minX), Int(part.minY), Int(part.width)]])
                await store.refresh()
                dismiss()
            } catch {
                problem = error.localizedDescription
            }
            isSaving = false
        }
    }
}

/// Reports how far the mouse was dragged since the button was pressed. Also works if the window was in the background.
private struct DragArea: NSViewRepresentable {
    let onDrag: (CGSize, Bool) -> Void

    final class Area: NSView {
        var onDrag: (CGSize, Bool) -> Void = { _, _ in }
        private var start = NSPoint.zero
        override var mouseDownCanMoveWindow: Bool { false }
        override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
        override func resetCursorRects() { addCursorRect(bounds, cursor: .openHand) }

        override func mouseDown(with event: NSEvent) {
            start = event.locationInWindow
            onDrag(.zero, true)
        }

        override func mouseDragged(with event: NSEvent) {
            // The y axis of windows points up.
            onDrag(CGSize(width: event.locationInWindow.x - start.x, height: start.y - event.locationInWindow.y), false)
        }
    }

    func makeNSView(context: Context) -> Area { Area() }
    func updateNSView(_ view: Area, context: Context) { view.onDrag = onDrag }
}
