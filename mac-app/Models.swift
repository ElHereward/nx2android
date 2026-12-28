import Foundation

struct AppState: Decodable, Equatable {
    var games: [Game] = []
    var gamesFolder = ""
    var devices: [Device] = []
    var devicesKnown = false
    var serial: String?
    var job: Job?
    var defaults: [String: OptionValue] = [:]
    var hasKey = false
    var setup: [Requirement]?
    var setupError = ""
    /// The folder with the user's pictures of devices
    var pictures = ""

    var isReady: Bool { missing(for: nil).isEmpty }
    /// What a port of this game still needs.
    func missing(for game: GameInfo?) -> [Requirement] {
        (setup ?? []).filter { !$0.ok && $0.required && !($0.name == "prod.keys" && game?.needsKeys == false) }
    }
}

struct Device: Decodable, Equatable, Identifiable {
    let serial, state, name, android, gpu: String
    let arm64: Bool?
    let free: Int64?
    var id: String { serial }
    var isReady: Bool { state == "device" }
    /// The name of its picture, if there is one.
    var picture: String? {
        let name = name.lowercased().filter { $0.isLetter || $0.isNumber }
        return ["thor", "odin2mini", "odin3"].first { name.contains($0) && !name.contains("portal") && !name.contains("lite") }
    }
}

struct Requirement: Decodable, Equatable, Identifiable {
    let name, detail, fix: String
    let ok, required: Bool
    var id: String { name }
}

/// What porter says about the files of a game.
struct GameInfo: Decodable, Equatable {
    let titleID, status, tested, package, reason, pack, display: String
    let supported, experimental: Bool
    /// Ported with the engine for Switch 2 games, which does not have every option.
    let switch2: Bool
    /// False with only NUP containers in the folder, which are not encrypted.
    let needsKeys: Bool
    let versions: [String]
    let updates, dlc, compressed: Int
}

/// A finished port: the APK and the data pack beside it.
struct Port: Decodable, Equatable, Identifiable {
    let name, apk, data, title, titleID, package, version, display, language, made: String
    let bytes: Int64
    var id: String { name }
}

struct Game: Decodable, Equatable, Identifiable {
    let name, title, folder, state, error, icon: String
    let dumps: [String]
    let dumpBytes: Int64
    let ports: [Port]
    let options: [String: OptionValue]
    let info: GameInfo?
    let port: String?
    let outdated: String?
    let installed: Bool?
    let seconds: [String: Int]

    var id: String { name }
    var currentPort: Port? { ports.first { $0.name == port } }
    var isInstalled: Bool { installed == true }
    var triesAnyway: Bool { info?.experimental == true && options["experimental"] == .bool(true) }
    var canPort: Bool { info.map { $0.supported } == true || triesAnyway }

    /// What is left to do until the game is on the device.
    func remainingSteps(hasDevice: Bool) -> [StepKind] {
        let needsPort = currentPort == nil || outdated != nil
        return (needsPort && canPort ? [.port] : []) + (hasDevice && (currentPort != nil || canPort) ? [.install] : [])
    }
}

enum StepKind: String, Decodable {
    case port, install, export, `import`, host, driver, logs, tools
}

struct Stage: Decodable, Equatable {
    let k, n: Int
    let name, step, state, summary: String
    let seconds: Double
}

struct Progress: Decodable, Equatable {
    var frac, done, total, eta: Double?
    var unit, note: String?
}

struct Job: Decodable, Equatable {
    let game: String
    let steps: [StepKind]
    let current: Int
    let status, error: String
    let reason: String?
    let stages: [Stage]
    let progress: Progress
    let stepSeconds, seconds: Double

    var isRunning: Bool { status == "running" }
    var step: StepKind { steps[min(current, steps.count - 1)] }
}

/// The value of an option of a port: a switch, a number, a text or a list of paths.
enum OptionValue: Decodable, Equatable {
    case bool(Bool), int(Int), string(String), list([String])

    init(from decoder: Decoder) throws {
        let value = try decoder.singleValueContainer()
        if let v = try? value.decode(Bool.self) { self = .bool(v) }
        else if let v = try? value.decode(Int.self) { self = .int(v) }
        else if let v = try? value.decode(String.self) { self = .string(v) }
        else { self = .list(try value.decode([String].self)) }
    }

    var json: Any {
        switch self {
        case .bool(let v): v
        case .int(let v): v
        case .string(let v): v
        case .list(let v): v
        }
    }
    var bool: Bool? { if case .bool(let v) = self { v } else { nil } }
    var int: Int? { if case .int(let v) = self { v } else { nil } }
    var string: String? { if case .string(let v) = self { v } else { nil } }
    var list: [String]? { if case .list(let v) = self { v } else { nil } }
}

struct Output: Decodable {
    let next: Int
    let lines: [String]
}

struct Save: Decodable, Equatable, Identifiable {
    let name: String
    let time: Double
    let bytes: Int64
    var id: String { name }
}

/// A picture of a game that one of the stores has, and the square of it to propose.
struct FoundPicture: Decodable, Identifiable {
    let path, store, title: String
    let square: [Int]
    var id: String { path }
}

struct LogFile: Decodable, Identifiable, Hashable {
    let path, name: String
    let size: Int
    let time: Double
    var id: String { path }
}

struct Profile: Decodable, Identifiable {
    let id, name, status, tested: String
    let switch2: Bool
}

struct ToolDownload: Decodable {
    let name, version, url, license: String
    let size: Int64
}

struct Configuration: Decodable, Equatable {
    var own: [String: String] = [:]
    /// Values of porter.local.json, which win over the own ones.
    var local: [String: String] = [:]
}
