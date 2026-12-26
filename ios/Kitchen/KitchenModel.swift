import Foundation
import SwiftUI
import WebKit

enum Panel: String, Identifiable {
    case inbox, recipe, receipt, offline, export, share
    #if DEBUG
    case storeLab
    #endif
    var id: String { rawValue }
}

struct KitchenIssue: LocalizedError {
    let message: String
    var errorDescription: String? { message }
}

enum Site {
    static let host = (Bundle.main.object(forInfoDictionaryKey: "RBHost") as? String ?? "").lowercased()
    static let version = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "0.0.0"
    static let build = Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "0"
    static var nativeToken: String { "ArbyNative/\(version).\(build)" }
    static var base: URL? {
        guard !host.isEmpty, !host.hasSuffix(".example"), !host.contains("/"),
              let url = URL(string: "https://" + host), accepts(url) else { return nil }
        return url
    }

    static func accepts(_ url: URL?) -> Bool {
        guard let url else { return false }
        return url.scheme == "https" && url.host?.lowercased() == host && url.user == nil
            && url.password == nil && (url.port == nil || url.port == 443)
    }

    // Restore a suspended WebKit process with a fresh GET. Never replay form
    // submissions, one-time links, imports or a new-chat instruction.
    static func returnPath(for url: URL?) -> String {
        guard let url, accepts(url), let parts = URLComponents(url: url, resolvingAgainstBaseURL: false) else { return "/" }
        let path = parts.percentEncodedPath
        let keys: Set<String>
        switch path {
        case "/chat", "/": keys = ["id"]
        case "/plan/cook": keys = ["date", "key", "now"]
        case "/calendar": keys = ["date"]
        case "/settings": keys = ["tab"]
        case "/library", "/pantry", "/plan/grocery", "/cooking", "/history": return path
        default:
            return path.range(of: #"^/library/(cook|view)/[A-Za-z0-9_-]+$"#, options: .regularExpression) != nil ? path : "/"
        }
        var result = URLComponents()
        result.percentEncodedPath = path
        let kept = parts.queryItems?.filter { keys.contains($0.name) }
        if let kept, !kept.isEmpty { result.queryItems = kept }
        return result.string ?? "/"
    }
}

@MainActor
final class KitchenModel: ObservableObject {
    @Published var panel: Panel?
    @Published var appearance: ColorScheme?
    @Published var checklist = DeviceChecklist.load()
    @Published var offline = false
    @Published var ready = false
    @Published var opening = true
    @Published var inbox: [Capture] = []
    @Published var notice: String?
    @Published var sharedText = ""
    @Published var exportURL: URL?
    let agent = AgentBridge()
    weak var web: WKWebView?
    @Published var period: ShoppingPeriod = .fortnight
    let alerts = TimerAlerts()
    private(set) var scope = ""
    private var guest = false
    private var queued: Capture?
    private var shouldRefreshShopping = false
    private var lastOffered: UUID?

    func load(_ path: String = "/") {
        guard let root = Site.base, let url = URL(string: path, relativeTo: root)?.absoluteURL,
              Site.accepts(url) else { offline = true; return }
        offline = false
        ready = false
        opening = true
        web?.load(URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 25))
    }

    func reopen() {
        // A dismissed capture can still be reviewed in the private inbox.
        queued = nil
        load(Site.returnPath(for: web?.url))
    }

    func didLoad(scope newValue: String, guest: Bool) {
        self.guest = guest
        offline = false
        opening = false
        ready = true
        if !scope.isEmpty && scope != newValue { alerts.cancel() }
        scope = newValue
        if let current = checklist, current.snapshot.scope != newValue {
            checklist = nil
            do { try DeviceChecklist.remove() }
            catch { notice = "Couldn’t clear a previous list on this iPhone. Try again with the device unlocked." }
        }
        if queued != nil {
            Task { await finishImport() }
        } else {
            readInbox(offer: true)
        }
    }

    func readInbox(offer: Bool) {
        do {
            inbox = try KitchenFiles.incoming()
            if offer, ready, panel == nil, let item = inbox.first, lastOffered != item.id {
                lastOffered = item.id
                panel = .inbox
            }
        } catch {
            if !offer { notice = "Couldn’t open shared items. Unlock your iPhone and try again." }
        }
    }

    func remove(_ item: Capture) {
        do { try KitchenFiles.discard(item); readInbox(offer: false) }
        catch { notice = "Couldn’t remove this item from the inbox." }
    }

    func importItem(_ item: Capture) async throws {
        guard item.valid, let web, Site.accepts(web.url), !offline else {
            throw KitchenIssue(message: "Check the text and reconnect to your kitchen.")
        }
        if item.kind == .link && (scope.isEmpty || guest) {
            throw KitchenIssue(message: "Save or sign in to a kitchen before importing a website. The link will stay here.")
        }
        let permitted = try await web.callAsyncJavaScript("return await window.RBPhone.prepare()",
            arguments: [:], in: nil, contentWorld: .page)
        guard (permitted as? Bool) == true else {
            throw KitchenIssue(message: "Open your kitchen and try again.")
        }
        // Keep scans in the same private inbox until a review form accepts them.
        if !inbox.contains(where: { $0.id == item.id }) { try KitchenFiles.keep(item) }
        queued = item
        panel = nil
        load(item.kind == .receipt ? "/pantry" : "/library/import-review?kind=" + item.kind.rawValue)
    }

    private func finishImport() async {
        guard let item = queued, let web, Site.accepts(web.url) else { return }
        queued = nil
        do {
            let result = try await web.callAsyncJavaScript("return window.RBPhone.receive(payload)",
                arguments: ["payload": ["kind": item.kind.rawValue, "text": item.text]],
                in: nil, contentWorld: .page)
            guard (result as? Bool) == true else {
                notice = "The item is still in Shared with Arby. Check your sign-in or open it again."
                return
            }
            remove(item)
        } catch {
            notice = "Couldn’t open this item yet. It’s still in Shared with Arby."
        }
    }

    func refreshList() async throws {
        guard let web, Site.accepts(web.url), !offline else {
            throw KitchenIssue(message: "Reconnect to your kitchen and try again.")
        }
        let held = checklist
        let expected = scope
        let range = period.rawValue
        let request: Any
        if let edits = held?.payload { request = edits } else { request = NSNull() }
        let output: Any?
        do {
            output = try await web.callAsyncJavaScript("return await window.RBPhone.checklist(period, edits)",
                arguments: ["period": range, "edits": request], in: nil, contentWorld: .page)
        } catch { throw KitchenIssue(message: "Open your kitchen online to sync.") }
        guard let raw = output as? String, let bytes = raw.data(using: .utf8), expected == scope else {
            throw KitchenIssue(message: "Your kitchen changed. Review your shopping list.")
        }
        if let issue = try? JSONDecoder().decode([String: String].self, from: bytes), let reason = issue["error"] {
            throw KitchenIssue(message: reason)
        }
        let snapshot = try JSONDecoder().decode(GrocerySnapshot.self, from: bytes)
        guard !snapshot.scope.isEmpty, snapshot.period == range, expected.isEmpty || expected == snapshot.scope else {
            throw KitchenIssue(message: "Your kitchen changed. Reopen your shopping list.")
        }
        scope = snapshot.scope
        let copy = DeviceChecklist(snapshot: snapshot)
        try copy.save()
        checklist = copy
        shouldRefreshShopping = held?.payload != nil
    }

    func didDismiss() {
        if let url = exportURL {
            try? FileManager.default.removeItem(at: url)
            exportURL = nil
        }
        sharedText = ""
        if shouldRefreshShopping, web?.url?.path == "/plan/grocery" { web?.reload() }
        shouldRefreshShopping = false
    }
}
