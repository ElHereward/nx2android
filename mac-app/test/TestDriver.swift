import SwiftUI

/// Only in the test copy (python -m gui.mac --test-copy <folder>). Reads one command per line from <folder>/commands.txt and draws the windows into files there, so
/// a test needs no permission for screen recording or accessibility. Answers go to <folder>/answers.txt.
///   shot <name> [window]    draw a window (0: the first one) into <name>.png
///   size <w> <h>            of the first window
///   click <x> <y>           in points from the top left of the front window or its sheet; drag <x> <y> <x> <y> likewise; type <text>; key <code>
///   scroll <y>              the page of the game to this place
///   select <game>, add <path>, start <step…>, cancel, job <request> <json>, option <name> <json>, picture <path>, menu <title>, front, state, quit
@MainActor
enum TestDriver {
    private static let folder = URL(fileURLWithPath: Bundle.main.object(forInfoDictionaryKey: "Nx2aTestFolder") as? String ?? "/tmp")
    private static var done = 0
    private static var timer: Timer?

    static func start(_ store: Store) {
        guard timer == nil else { return }
        timer = Timer.scheduledTimer(withTimeInterval: 0.2, repeats: true) { _ in MainActor.assumeIsolated { read(store) } }
    }

    private static func read(_ store: Store) {
        guard let all = try? String(contentsOf: folder.appending(path: "commands.txt"), encoding: .utf8) else { return }
        let lines = all.components(separatedBy: "\n").dropLast()
        guard lines.count > done else { return }
        let line = lines[done]
        done += 1
        let answer = run(line, store)
        let file = folder.appending(path: "answers.txt")
        let old = (try? String(contentsOf: file, encoding: .utf8)) ?? ""
        try? (old + "\(done) \(line): \(answer)\n").write(to: file, atomically: true, encoding: .utf8)
    }

    private static var windows: [NSWindow] { NSApp.windows.filter { $0.isVisible && $0.contentView != nil && $0.frame.width > 100 } }
    private static var front: NSWindow? { windows.first { $0.sheetParent != nil } ?? windows.first { $0.isKeyWindow } ?? windows.first }

    private static func run(_ line: String, _ store: Store) -> String {
        let words = line.split(separator: " ").map(String.init)
        let rest = line.split(separator: " ", maxSplits: 1).dropFirst().first.map(String.init) ?? ""
        let numbers = words.dropFirst().compactMap(Double.init)
        switch words.first {
        case "shot":
            let number = words.count > 2 ? Int(words[2]) : nil
            guard let window = number.map({ $0 < windows.count ? windows[$0] : nil }) ?? front, let view = window.contentView?.superview ?? window.contentView,
                  let picture = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { return "no window" }
            view.cacheDisplay(in: view.bounds, to: picture)
            // The list of the sidebar sits on a blurred background, which this way of drawing leaves out together with the list: draw it on its own.
            if let list = find(in: view, where: { $0.documentView is NSTableView && $0.frame.width < 400 })?.documentView, let part = list.bitmapImageRepForCachingDisplay(in: list.bounds) {
                list.cacheDisplay(in: list.bounds, to: part)
                var place = list.convert(list.visibleRect, to: view)
                if view.isFlipped { place.origin.y = view.bounds.height - place.maxY }
                NSGraphicsContext.saveGraphicsState()
                NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: picture)
                let seen = list.visibleRect
                part.draw(in: place, from: NSRect(x: seen.minX, y: list.bounds.height - seen.maxY, width: seen.width, height: seen.height), operation: .sourceOver, fraction: 1, respectFlipped: false, hints: nil)
                NSGraphicsContext.restoreGraphicsState()
            }
            try? picture.representation(using: .png, properties: [:])?.write(to: folder.appending(path: words[1] + ".png"))
            return "\(window.title) \(Int(view.bounds.width))x\(Int(view.bounds.height)) of \(windows.count) windows, number \(window.windowNumber)"
        case "size": windows.first?.setContentSize(NSSize(width: numbers[0], height: numbers[1]))
        case "click": mouse([(numbers[0], numbers[1])])
        case "drag": mouse([(numbers[0], numbers[1]), (numbers[2], numbers[3])])
        case "type": for letter in rest { key(String(letter), 0) }
        case "key": key(numbers[0] == 36 ? "\r" : numbers[0] == 53 ? "\u{1b}" : "", UInt16(numbers[0]))
        case "scroll":
            guard let scroll = find(in: windows.first?.contentView, where: { ($0.documentView?.frame.height ?? 0) > $0.frame.height && $0.frame.width > 500 }) else { return "nothing scrolls" }
            scroll.contentView.scroll(to: NSPoint(x: 0, y: numbers[0] - scroll.contentInsets.top))
            scroll.reflectScrolledClipView(scroll.contentView)
        case "select": store.selection = rest
        case "add": store.open([URL(fileURLWithPath: rest)])
        case "start": if let game = store.selected { store.start(words.dropFirst().compactMap(StepKind.init), of: game) }
        case "cancel": store.cancel()
        case "job":   // a request of the backend for this game and device, without the question that the window asks first
            guard let game = store.selected, let more = try? JSONSerialization.jsonObject(with: Data(words.dropFirst(2).joined(separator: " ").utf8)) as? [String: Any] else { return "what?" }
            store.startJob(words[1], more.merging(["game": game.name, "serial": store.state.serial ?? ""]) { old, _ in old })
        case "option":
            guard let game = store.selected else { return "no game" }
            let json = words.dropFirst(2).joined(separator: " "), value = try? JSONDecoder().decode(OptionValue.self, from: Data(json.utf8))
            if value == nil, json != "null" { return "what?" }
            store.set(words[1], value, of: game)
        case "picture": if let game = store.selected { store.openPicture(URL(fileURLWithPath: rest), for: game) }
        case "menu":   // the item with this title, wherever it is in the menu bar
            guard let item = NSApp.mainMenu?.items.compactMap(\.submenu).flatMap(\.items).first(where: { $0.title == rest }), let menu = item.menu else {
                return NSApp.mainMenu?.items.compactMap(\.submenu).flatMap(\.items).map(\.title).joined(separator: " | ") ?? ""
            }
            menu.performActionForItem(at: menu.index(of: item))
        case "state":
            let job = store.state.job.map { "\($0.steps.map(\.rawValue)) \($0.status) \($0.stages.last?.name ?? "") \($0.reason ?? "") \($0.error)" } ?? "no job"
            return "\(store.state.games.map { "\($0.name) \($0.state) installed \($0.installed.map(String.init) ?? "?")" }) \(store.selection ?? "-") | \(windows.map { $0.occlusionState.contains(.visible) }) | \(job) | \(store.problem ?? "no problem") | \(store.lines.count) lines"
        case "front": windows.first?.orderFrontRegardless()   // a covered window is not drawn again
        case "quit": NSApp.terminate(nil)
        default: return "unknown"
        }
        return "ok"
    }

    private static func find(in view: NSView?, where fits: (NSScrollView) -> Bool) -> NSScrollView? {
        guard let view else { return nil }
        if let scroll = view as? NSScrollView, fits(scroll) { return scroll }
        for child in view.subviews { if let found = find(in: child, where: fits) { return found } }
        return nil
    }

    private static func mouse(_ points: [(Double, Double)]) {
        guard let window = front, let height = window.contentView?.superview?.bounds.height else { return }
        func post(_ type: NSEvent.EventType, _ point: (Double, Double)) {
            if let event = NSEvent.mouseEvent(with: type, location: NSPoint(x: point.0, y: height - point.1), modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                                              windowNumber: window.windowNumber, context: nil, eventNumber: 0, clickCount: 1, pressure: 1) { NSApp.postEvent(event, atStart: false) }
        }
        post(.leftMouseDown, points[0])
        for point in points.dropFirst() { post(.leftMouseDragged, point) }
        post(.leftMouseUp, points.last!)
    }

    private static func key(_ letters: String, _ code: UInt16) {
        for type in [NSEvent.EventType.keyDown, .keyUp] {
            if let event = NSEvent.keyEvent(with: type, location: .zero, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: front?.windowNumber ?? 0,
                                            context: nil, characters: letters, charactersIgnoringModifiers: letters, isARepeat: false, keyCode: code) { NSApp.postEvent(event, atStart: false) }
        }
    }
}
