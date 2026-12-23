import Foundation

/// An answer of the backend that says what went wrong. `reason` names one of the explanations in Texts.swift.
struct BackendError: LocalizedError {
    let message: String
    let reason: String?
    var errorDescription: String? {
        guard let known = explanation(of: reason) else { return message }
        return message.isEmpty || reason == "backend" ? known : known + "\n\n" + message
    }
}

/// Runs `python -m gui.mac --backend` and exchanges one JSON object per line with it.
@MainActor
final class Backend {
    private let process = Process()
    private let input = Pipe()
    private var waiting: [Int: CheckedContinuation<Data, Error>] = [:]
    private var lastID = 0
    private var buffer = Data()
    var onExit: (() -> Void)?

    static let root = URL(fileURLWithPath: Bundle.main.object(forInfoDictionaryKey: "Nx2aRoot") as? String ?? "/")
    private static let python = Bundle.main.object(forInfoDictionaryKey: "Nx2aPython") as? String ?? ""
    /// What the backend itself says when it cannot start
    nonisolated static let errors = FileManager.default.temporaryDirectory.appending(path: "nx2android-backend.log")

    func start() throws {
        guard FileManager.default.fileExists(atPath: Self.root.appending(path: "gui/mac/backend.py").path) else {
            throw BackendError(message: Self.root.path, reason: "moved")
        }
        guard FileManager.default.isExecutableFile(atPath: Self.python) else { throw BackendError(message: Self.python, reason: "python") }
        // A closed pipe must be an error of the write, not the end of this program.
        signal(SIGPIPE, SIG_IGN)
        FileManager.default.createFile(atPath: Self.errors.path, contents: nil)

        let output = Pipe()
        process.executableURL = URL(fileURLWithPath: Self.python)
        process.arguments = ["-m", "gui.mac", "--backend"]
        process.currentDirectoryURL = Self.root
        process.environment = ProcessInfo.processInfo.environment.merging(["PYTHONUTF8": "1"]) { $1 }
        process.standardInput = input
        process.standardOutput = output
        process.standardError = try? FileHandle(forWritingTo: Self.errors)
        output.fileHandleForReading.readabilityHandler = { handle in
            let data = handle.availableData
            if data.isEmpty { handle.readabilityHandler = nil }
            DispatchQueue.main.async { MainActor.assumeIsolated { self.receive(data) } }
        }
        try process.run()
    }

    /// Closing the input makes the backend cancel its job and end.
    func stop() {
        onExit = nil
        try? input.fileHandleForWriting.close()
        if process.isRunning { process.waitUntilExit() }
    }

    private func receive(_ data: Data) {
        guard !data.isEmpty else {
            for continuation in waiting.values { continuation.resume(throwing: BackendError(message: "", reason: "backend")) }
            waiting = [:]
            onExit?()
            return
        }
        buffer.append(data)
        while let end = buffer.firstIndex(of: 10) {
            let line = buffer[buffer.startIndex..<end]
            buffer = Data(buffer[buffer.index(after: end)...])
            guard let answer = try? JSONSerialization.jsonObject(with: line) as? [String: Any],
                  let id = answer["id"] as? Int, let continuation = waiting.removeValue(forKey: id) else { continue }
            if let error = answer["error"] as? String {
                continuation.resume(throwing: BackendError(message: error, reason: answer["reason"] as? String))
            } else {
                let result = answer["result"] ?? NSNull()
                continuation.resume(returning: (try? JSONSerialization.data(withJSONObject: result, options: .fragmentsAllowed)) ?? Data())
            }
        }
    }

    @discardableResult
    func send(_ action: String, _ options: [String: Any?] = [:]) async throws -> Data {
        guard process.isRunning else { throw BackendError(message: "", reason: "backend") }
        lastID += 1
        let id = lastID
        let request: [String: Any] = ["id": id, "action": action, "options": options.compactMapValues { $0 }]
        let line = try JSONSerialization.data(withJSONObject: request) + [10]
        return try await withCheckedThrowingContinuation { continuation in
            waiting[id] = continuation
            do {
                try input.fileHandleForWriting.write(contentsOf: line)
            } catch {
                waiting.removeValue(forKey: id)?.resume(throwing: BackendError(message: "", reason: "backend"))
            }
        }
    }

    func ask<Answer: Decodable>(_ type: Answer.Type, _ action: String, _ options: [String: Any?] = [:]) async throws -> Answer {
        try JSONDecoder().decode(type, from: try await send(action, options))
    }
}
