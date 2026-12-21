import Foundation

// One file per item lets the share sheet and the main app write independently.
// Neither the extension nor an external app receives a web cookie or an API key.
struct Capture: Codable, Identifiable, Equatable {
    enum Kind: String, Codable { case link, text, receipt }

    let id: UUID
    let created: Date
    var kind: Kind
    var text: String

    init(kind: Kind, text: String) {
        self.id = UUID()
        self.created = Date()
        self.kind = kind
        self.text = text.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    var title: String {
        if kind == .link, let host = URL(string: text)?.host { return host }
        return String((text.split(separator: "\n").first ?? "").prefix(90))
    }

    var valid: Bool {
        let clean = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !clean.isEmpty, clean.utf16.count <= (kind == .receipt ? 20000 : 60000) else { return false }
        guard kind == .link else { return true }
        guard let url = URL(string: clean) else { return false }
        return ["https", "http"].contains(url.scheme?.lowercased() ?? "")
            && url.host != nil && url.user == nil && url.password == nil && clean.utf16.count <= 4096
    }
}

enum KitchenFiles {
    enum Failure: Error { case groupUnavailable, invalidItem }
    private static func inbox() throws -> URL {
        let manager = FileManager.default
        guard let group = Bundle.main.object(forInfoDictionaryKey: "RBAppGroup") as? String,
              let root = manager.containerURL(forSecurityApplicationGroupIdentifier: group) else {
            throw Failure.groupUnavailable
        }
        return try protectedFolder(root.appendingPathComponent("Incoming", isDirectory: true))
    }

    static func protectedFolder(_ path: URL) throws -> URL {
        try FileManager.default.createDirectory(at: path, withIntermediateDirectories: true,
            attributes: [.protectionKey: FileProtectionType.complete])
        var values = URLResourceValues()
        values.isExcludedFromBackup = true
        var folder = path
        try folder.setResourceValues(values)
        return folder
    }

    static func keep(_ item: Capture) throws {
        guard item.valid else { throw Failure.invalidItem }
        let path = try inbox().appendingPathComponent(item.id.uuidString).appendingPathExtension("json")
        try JSONEncoder().encode(item).write(to: path, options: [.atomic, .completeFileProtection])
    }

    static func incoming() throws -> [Capture] {
        let files = try FileManager.default.contentsOfDirectory(at: inbox(), includingPropertiesForKeys: nil)
        return files.filter { $0.pathExtension == "json" }.compactMap { url -> Capture? in
            guard let data = try? Data(contentsOf: url),
                  let item = try? JSONDecoder().decode(Capture.self, from: data),
                  item.valid, url.deletingPathExtension().lastPathComponent == item.id.uuidString else { return nil }
            return item
        }.sorted { $0.created > $1.created }
    }

    static func discard(_ item: Capture) throws {
        let path = try inbox().appendingPathComponent(item.id.uuidString).appendingPathExtension("json")
        try FileManager.default.removeItem(at: path)
    }
}
