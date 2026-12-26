import Foundation
import SwiftUI
import UIKit
import WebKit

struct AgentChat: Identifiable, Decodable {
    let id, title: String
    let pinned: Bool
}

struct KitchenHit: Identifiable, Decodable {
    let id, kind, title, detail: String
}

struct AgentModel: Identifiable, Decodable {
    let id, name, provider: String
    let supportsEffort: Bool
}

struct AgentState: Decodable {
    var text = "", placeholder = "", model = "", modelLabel = "", effort = ""
    var thread = "", initial = "", tool = ""
    var models = [AgentModel]()
    var efforts = [String]()
    var busy = false, canStop = false, ingredients = false, voiceAvailable = false
    var workspace = false, chatting = false, dark = false, modal = false, webComposer = false
    var revision = 0

    // Match the two web canvases exactly, including the black produce cutouts.
    var canvas: Color {
        if !dark { return Color(white: 250.0 / 255) }
        return workspace && !chatting ? .black : Color(white: 12.0 / 255)
    }
}

/// One web session owns the conversation, provider consent and persistence. The
/// native layer mirrors only control state. A document token invalidates work
/// still in flight when a new page or a different kitchen replaces this one.
@MainActor
final class AgentBridge: ObservableObject {
    weak var web: WKWebView?
    @Published private(set) var active = false
    @Published private(set) var page = ""
    @Published private(set) var state = AgentState()
    @Published private(set) var text = ""
    @Published private(set) var sidebar = false
    @Published private(set) var startInSearch = false
    @Published private(set) var history = [AgentChat]()
    @Published private(set) var loadingHistory = false
    @Published private(set) var historyError = ""
    @Published var focused = false {
        didSet {
            if focused != oldValue, active { invoke("keyboard", focused ? "show" : "hide") }
        }
    }
    private var revision = 0
    private var historyRequest = 0

    func reset() {
        active = false
        page = ""
        focused = false
        sidebar = false
        startInSearch = false
        clearHistory()
        revision = 0
        state = AgentState()
        text = ""
    }

    func receive(_ body: [String: Any]) {
        guard let token = body["page"] as? String, UUID(uuidString: token) != nil,
              page.isEmpty || page == token, let kind = body["kind"] as? String else { return }
        if kind == "state" {
            guard let raw = body["state"] as? [String: Any],
                  let next = Self.decode(AgentState.self, raw) else { return }
            let first = page.isEmpty
            page = token
            accept(next)
            if first {
                invoke("activate") { [weak self] result in
                    guard let self else { return }
                    if result as? Bool == true { self.active = true }
                    else { self.reset() }
                }
            }
        } else if active {
            switch kind {
            case "sidebar": openSidebar(search: body["search"] as? Bool == true)
            case "focus": focused = state.workspace && !state.busy && !state.modal && !state.webComposer
            case "blur": focused = false
            default: break
            }
        }
    }

    // A delayed echo of a preceding keystroke must never move the caret back.
    func accept(_ next: AgentState) {
        if next.thread != state.thread || next.revision >= revision {
            revision = next.revision
            if text != next.text { text = next.text }
        }
        state = next
        if next.modal || next.webComposer || next.busy || !next.workspace { focused = false }
    }

    func edit(_ value: String) {
        guard !state.busy, value != text, value.utf16.count <= 60_000 else { return }
        text = value
        revision += 1
        invoke("edit", value)
    }

    func foreground() {
        guard active, !sidebar, !focused, !state.modal, state.workspace, !state.chatting else { return }
        invoke("foreground")
    }

    func openSidebar(search: Bool = false) {
        guard active, !sidebar else { return }
        focused = false
        web?.endEditing(true)
        startInSearch = search
        sidebar = true
        loadHistory()
    }

    private func clearHistory() {
        historyRequest += 1
        history = []
        historyError = ""
        loadingHistory = false
    }

    func closeSidebar() {
        guard sidebar else { return }
        sidebar = false
        clearHistory()
        invoke("closeSidebar")
    }

    func search(_ query: String, completion: @escaping ([KitchenHit]?) -> Void) {
        guard sidebar, !query.isEmpty else { return }
        invoke("search", query) { [weak self] output in
            guard self?.sidebar == true else { return }
            completion(output.flatMap { Self.decode([KitchenHit].self, $0) })
        }
    }

    func loadHistory() { fetchHistory("history", "") }

    private func fetchHistory(_ action: String, _ value: String) {
        guard sidebar, !loadingHistory else { return }
        historyRequest += 1
        let request = historyRequest
        loadingHistory = true
        historyError = ""
        invoke(action, value) { [weak self] result in
            guard let self, self.sidebar, request == self.historyRequest else { return }
            self.loadingHistory = false
            guard let result, let rows = Self.decode([AgentChat].self, result) else {
                self.historyError = "Couldn’t refresh chats."
                return
            }
            self.history = rows
        }
    }

    func perform(_ action: String, _ value: String = "") {
        guard active else { return }
        if action == "height" { invoke(action, value); return }
        if action == "pin" { fetchHistory(action, value); return }
        // This is an in-window drawer, so WebKit can present confirmation
        // alerts immediately. Keep the selected row alive until JS consumes it.
        if sidebar {
            sidebar = false
            clearHistory()
        }
        if action == "send" {
            guard !state.busy, !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { return }
            state.busy = true
            focused = false
            invoke(action, text)
        } else { invoke(action, value) }
    }

    private static func decode<T: Decodable>(_ type: T.Type, _ object: Any) -> T? {
        guard JSONSerialization.isValidJSONObject(object),
              let data = try? JSONSerialization.data(withJSONObject: object) else { return nil }
        return try? JSONDecoder().decode(type, from: data)
    }

    private func invoke(_ action: String, _ value: String = "", completion: ((Any?) -> Void)? = nil) {
        guard let web, Site.accepts(web.url), !page.isEmpty else { completion?(nil); return }
        let token = page
        web.callAsyncJavaScript(
            "return await window.RBAgent?.perform(page, action, value, revision, target)",
            arguments: ["page": token, "action": action, "value": value, "revision": revision, "target": state.thread],
            in: nil, in: .page
        ) { [weak self] result in
            guard let self, self.page == token else { return }
            let output = try? result.get()
            if completion == nil && output as? Bool != true {
                // Never retry a submission whose result is unknown.
                self.invoke("deactivate") { _ in }
                self.reset()
            } else { completion?(output) }
        }
    }
}

/// One full-window background also paints behind the system keyboard's
/// rounded corners. Only the content above it responds to keyboard insets.
struct KitchenSurface: View {
    let kitchen: KitchenModel
    @ObservedObject var agent: AgentBridge
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        let covered = agent.sidebar
        ZStack {
            Group {
                if agent.active {
                    agent.state.canvas.ignoresSafeArea(.all)
                } else {
                    Color("KitchenBackground").ignoresSafeArea(.all)
                }
            }
            KitchenWebView(kitchen: kitchen)
                .ignoresSafeArea(.container)
                .allowsHitTesting(!covered)
                .accessibilityHidden(covered)
            AgentChrome(agent: agent)
                .allowsHitTesting(!covered)
                .accessibilityHidden(covered)
            ZStack(alignment: .leading) {
                if covered {
                    Color.black.opacity(0.38).ignoresSafeArea()
                        .contentShape(Rectangle())
                        .onTapGesture { agent.closeSidebar() }
                        .accessibilityHidden(true)
                        .transition(.opacity)
                    GeometryReader { frame in
                        KitchenSidebar(agent: agent)
                            .frame(width: min(406, frame.size.width * 0.9), height: frame.size.height)
                            .background(agent.state.dark ? Color(white: 0.047) : Color(white: 250.0 / 255),
                                        ignoresSafeAreaEdges: [.top, .leading, .bottom])
                            .accessibilityAddTraits(.isModal)
                    }
                    .transition(reduceMotion ? .opacity : .move(edge: .leading))
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .allowsHitTesting(covered)
            .animation(reduceMotion ? nil : .smooth(duration: 0.28), value: covered)
        }
    }
}

/// Keep the native editor mounted while sheets, search and voice take focus.
struct AgentChrome: View {
    @ObservedObject var agent: AgentBridge

    var body: some View {
        if agent.active {
            VStack(spacing: 0) {
                KitchenNavigation(agent: agent)
                    .frame(height: 56)
                    .background(agent.state.canvas, ignoresSafeAreaEdges: .top)
                Spacer(minLength: 0)
                if agent.state.workspace {
                    AgentComposer(agent: agent)
                        .frame(maxWidth: 720)
                        .padding(.horizontal, 18)
                        .padding(.bottom, 8)
                        .onGeometryChange(for: Int.self) { Int(ceil($0.size.height)) } action: {
                            agent.perform("height", String($0))
                        }
                        .opacity(agent.state.webComposer ? 0 : 1)
                        .allowsHitTesting(!agent.state.webComposer)
                        .accessibilityHidden(agent.state.webComposer)
                }
            }
            .id(agent.page)
            .opacity(agent.state.modal ? 0 : 1)
            .allowsHitTesting(!agent.state.modal)
            .accessibilityHidden(agent.state.modal)
        }
    }
}
