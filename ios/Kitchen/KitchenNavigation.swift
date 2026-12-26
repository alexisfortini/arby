import Foundation
import SwiftUI
import UIKit

@MainActor
struct KitchenNavigation: View {
    @ObservedObject var agent: AgentBridge
    @State private var selection = false

    var body: some View {
        HStack(spacing: 8) {
            if agent.state.workspace {
                sidebarButton
            } else {
                control("Close and return to Agent", action: "close") {
                    Image(systemName: "xmark")
                }
            }
            Spacer()
            if agent.state.workspace && agent.state.chatting {
                control("Conversation options", action: "threadMenu") {
                    Image(systemName: "ellipsis")
                }
            } else {
                if !agent.state.workspace { sidebarButton }
                control("Your kitchen and settings", action: "account") {
                    if agent.state.initial.isEmpty {
                        Image(systemName: "person")
                    } else {
                        Text(agent.state.initial).font(.headline).foregroundStyle(Color.accentColor)
                    }
                }
            }
        }
        .overlay {
            Button { activate("home") } label: {
                Text("Arby")
                    .font(.system(size: 27, weight: .heavy)).tracking(-1.3)
                    .foregroundStyle(arbyGradient)
                    .frame(width: 80, height: 44)
                    .contentShape(Rectangle())
            }
            .accessibilityLabel("Arby home")
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 6)
        .buttonStyle(.plain)
        .sensoryFeedback(.selection, trigger: selection)
    }

    private var sidebarButton: some View {
        control("Kitchen and chats", action: "sidebar") {
            Image(systemName: "line.3.horizontal")
        }
    }

    private func control<Content: View>(_ label: String, action: String,
                                        @ViewBuilder content: () -> Content) -> some View {
        Button { activate(action) } label: {
            content()
                .font(.body.weight(.medium))
                .dynamicTypeSize(...DynamicTypeSize.xxxLarge)
                .frame(width: 44, height: 44)
                .background(.regularMaterial, in: Circle())
                .shadow(color: .black.opacity(0.06), radius: 6, y: 2)
                .contentShape(Circle())
        }
        .accessibilityLabel(Text(label))
    }

    private func activate(_ action: String) {
        UIApplication.shared.sendAction(#selector(UIResponder.resignFirstResponder),
                                        to: nil, from: nil, for: nil)
        selection.toggle()
        if action == "sidebar" { agent.openSidebar() }
        else { agent.perform(action) }
    }
}

@MainActor
struct KitchenSidebar: View {
    @ObservedObject var agent: AgentBridge
    @Environment(\.dynamicTypeSize) private var typeSize
    @FocusState private var searching: Bool
    @State private var query = ""
    @State private var showingSearch = false
    @State private var hits = [KitchenHit]()
    @State private var loading = false
    @State private var failed = false
    @State private var searchID = UUID()
    @State private var selection = false

    private var filter: String { query.trimmingCharacters(in: .whitespacesAndNewlines) }
    private let insets = EdgeInsets(top: 2, leading: 22, bottom: 2, trailing: 18)

    var body: some View {
        VStack(spacing: 0) {
            if showingSearch {
                searchField
            } else {
                drawerHeader
            }
            List {
                if !showingSearch {
                    Section {
                        destination("New", icon: "square.and.pencil", action: "new")
                        Button { beginSearch() } label: {
                            HStack(spacing: 14) {
                                icon("magnifyingglass")
                                Text("Search").font(.body.weight(.medium))
                            }
                            .frame(maxWidth: .infinity, minHeight: 44, alignment: .leading)
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .keyboardShortcut("k", modifiers: .command)
                        destination("Plan", icon: "calendar")
                        destination("Recipes", icon: "book")
                        destination("Pantry", icon: "carrot")
                        destination("Shop", icon: "basket")
                        destination("Cook", icon: "frying.pan")
                    }
                    .listRowSeparator(.hidden)
                    .listRowInsets(insets)
                    .listRowBackground(Color.clear)
                }
                if showingSearch && !filter.isEmpty {
                    results
                } else {
                    history
                }
            }
            .listStyle(.plain)
            .scrollContentBackground(.hidden)
            .scrollDismissesKeyboard(.interactively)
            if !showingSearch {
                Divider().padding(.horizontal, 20)
                accountBar
            }
        }
        .foregroundStyle(.primary)
        .accessibilityAction(.escape) { close() }
        .sensoryFeedback(.selection, trigger: selection)
        .onAppear { if agent.startInSearch { beginSearch() } }
        .onChange(of: filter) { _, _ in scheduleSearch() }
        .task(id: searchID) {
            let term = filter, id = searchID
            guard !term.isEmpty, showingSearch else { return }
            do { try await Task.sleep(for: .milliseconds(220)) } catch { return }
            guard !Task.isCancelled else { return }
            agent.search(term) { response in
                guard id == searchID, showingSearch, term == filter else { return }
                loading = false
                failed = response == nil
                hits = response ?? []
            }
        }
    }

    private var drawerHeader: some View {
        HStack {
            Text("Arby").font(.system(size: 27, weight: .heavy)).tracking(-1.3)
                .foregroundStyle(arbyGradient)
            Spacer()
            Button { close() } label: {
                Image(systemName: "xmark").font(.body.weight(.medium))
                    .frame(width: 44, height: 44)
                    .background(.primary.opacity(0.075), in: Circle())
            }
            .accessibilityLabel("Close")
            .buttonStyle(.plain)
        }
        .frame(height: 64)
        .padding(.leading, 22)
        .padding(.trailing, 16)
        .contentShape(Rectangle())
        .gesture(DragGesture(minimumDistance: 16).onEnded { value in
            if value.predictedEndTranslation.width < -70 &&
                abs(value.translation.width) > abs(value.translation.height) { close() }
        })
    }

    private func beginSearch() {
        showingSearch = true
        searching = true
    }

    private func scheduleSearch() {
        searchID = UUID()
        hits = []
        failed = false
        loading = !filter.isEmpty
    }

    private func close() {
        searching = false
        if showingSearch {
            showingSearch = false
            query = ""
        } else {
            agent.closeSidebar()
        }
    }

    private func icon(_ symbol: String) -> some View {
        Image(systemName: symbol)
            .font(.title3)
            .foregroundStyle(Color.accentColor)
            .frame(width: 26)
            .accessibilityHidden(true)
    }

    private func destination(_ name: String, icon symbol: String, action: String = "tool") -> some View {
        let selected = agent.state.tool == name
        return Button { choose(action, action == "tool" ? name : "") } label: {
            HStack(spacing: 14) {
                icon(symbol)
                Text(name).font(.body.weight(.medium))
                if selected {
                    Spacer()
                    Image(systemName: "checkmark").foregroundStyle(Color.accentColor)
                }
            }
            .frame(maxWidth: .infinity, minHeight: 44, alignment: .leading)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(selected ? .isSelected : [])
    }

    private var searchField: some View {
        HStack(spacing: 8) {
            HStack(spacing: 8) {
                Image(systemName: "magnifyingglass").foregroundStyle(.secondary)
                TextField("Search", text: $query)
                    .focused($searching)
                    .autocorrectionDisabled()
                    .textInputAutocapitalization(.never)
                    .submitLabel(.search)
                    .onSubmit { searching = false }
                    .onAppear { searching = true }
                    .onChange(of: query) { _, value in
                        if value.count > 120 { query = String(value.prefix(120)) }
                    }
                if !query.isEmpty {
                    Button { query = ""; searching = true } label: {
                        Image(systemName: "xmark.circle.fill").foregroundStyle(.secondary)
                            .frame(width: 44, height: 44)
                    }.accessibilityLabel("Clear search")
                }
            }
            .padding(.leading, 14)
            .frame(minHeight: 44)
            .background(.primary.opacity(0.085), in: Capsule())
            Button { close() } label: {
                Image(systemName: "xmark").frame(width: 44, height: 44).contentShape(Circle())
            }.accessibilityLabel("Cancel search").keyboardShortcut(.cancelAction)
        }
        .buttonStyle(.plain)
        .padding(.leading, 16)
        .padding(.trailing, 8)
        .frame(minHeight: 64)
    }

    private func symbol(_ kind: String) -> String {
        switch kind {
        case "Recipe": return "book"
        case "Plan": return "calendar"
        case "Pantry": return "carrot"
        case "Shop": return "basket"
        case "Cook": return "frying.pan"
        case "History": return "clock.arrow.circlepath"
        case "Idea": return "lightbulb"
        case "Settings": return "gearshape"
        default: return "bubble.left"
        }
    }

    private var resultGroups: [String] {
        hits.reduce(into: [String]()) { groups, hit in
            if !groups.contains(hit.kind) { groups.append(hit.kind) }
        }
    }

    @ViewBuilder private var results: some View {
        if loading || failed || hits.isEmpty {
            HStack {
                Spacer()
                if loading {
                    ProgressView().accessibilityLabel("Searching")
                } else if failed {
                    Button("Retry search") { scheduleSearch() }
                } else {
                    Text("No results").foregroundStyle(.secondary)
                }
                Spacer()
            }
            .padding(.top, 24)
            .listRowSeparator(.hidden)
            .listRowBackground(Color.clear)
        } else {
            ForEach(resultGroups, id: \.self) { kind in
                Section {
                    ForEach(hits.filter { $0.kind == kind }) { hit in
                        Button { choose("result", hit.id) } label: {
                            HStack(spacing: 14) {
                                icon(symbol(kind))
                                VStack(alignment: .leading, spacing: 3) {
                                    Text(hit.title).font(.body.weight(.medium))
                                        .lineLimit(typeSize.isAccessibilitySize ? nil : 2)
                                    if !hit.detail.isEmpty {
                                        Text(hit.detail).font(.subheadline).foregroundStyle(.secondary)
                                            .lineLimit(typeSize.isAccessibilitySize ? nil : 2)
                                    }
                                }
                                .multilineTextAlignment(.leading)
                            }
                            .padding(.vertical, 6)
                            .frame(maxWidth: .infinity, minHeight: 44, alignment: .leading)
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                    }
                } header: {
                    Text(["Chat":"Chats", "Recipe":"Recipes", "Idea":"Ideas"][kind] ?? kind)
                        .textCase(nil).foregroundStyle(.secondary)
                }
                .listRowInsets(insets)
                .listRowSeparator(.hidden)
                .listRowBackground(Color.clear)
            }
        }
    }

    @ViewBuilder private var history: some View {
        let matches = agent.history
        if !agent.historyError.isEmpty {
            HStack {
                Text(agent.historyError).foregroundStyle(.secondary)
                Spacer()
                Button("Retry") { agent.loadHistory() }.disabled(agent.loadingHistory)
            }
            .listRowSeparator(.hidden).listRowBackground(Color.clear)
        }
        if !matches.isEmpty {
            chats("Pinned", rows: matches.filter(\.pinned))
            chats("Recent", rows: matches.filter { !$0.pinned })
        } else if agent.loadingHistory {
            ProgressView("Loading chats").frame(maxWidth: .infinity).listRowSeparator(.hidden).listRowBackground(Color.clear)
        } else if agent.historyError.isEmpty {
            Text("No chats yet")
                .foregroundStyle(.secondary)
                .frame(maxWidth: .infinity, minHeight: 60)
                .listRowSeparator(.hidden).listRowBackground(Color.clear)
        }
    }

    @ViewBuilder private func chats(_ title: String, rows: [AgentChat]) -> some View {
        if !rows.isEmpty {
            Section {
                ForEach(rows) { chat in
                    chatRow(chat)
                }
            } header: {
                Text(title).textCase(nil).foregroundStyle(.secondary)
            }
            .listRowSeparator(.hidden)
            .listRowInsets(EdgeInsets(top: 1, leading: 22, bottom: 1, trailing: 12))
        }
    }

    private func chatRow(_ chat: AgentChat) -> some View {
        let selected = agent.state.workspace && agent.state.thread == chat.id
        return HStack(spacing: 4) {
            Button { choose("openChat", chat.id) } label: {
                Text(chat.title)
                    .lineLimit(typeSize.isAccessibilitySize ? nil : 1)
                    .multilineTextAlignment(.leading)
                    .frame(maxWidth: .infinity, minHeight: 44, alignment: .leading)
                    .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityAddTraits(selected ? .isSelected : [])
            .contextMenu {
                pin(chat)
                editActions(chat)
            }
            Menu {
                pin(chat)
                editActions(chat)
            } label: {
                Image(systemName: "ellipsis").foregroundStyle(.secondary).frame(width: 44, height: 44)
            }
            .buttonStyle(.plain)
            .accessibilityLabel("Options for \(chat.title)")
        }
        .listRowBackground(
            RoundedRectangle(cornerRadius: 14, style: .continuous)
                .fill(Color.primary.opacity(selected ? 0.07 : 0)).padding(.horizontal, 10)
        )
        .swipeActions(edge: .leading, allowsFullSwipe: false) { pin(chat).tint(.accentColor) }
        .swipeActions(edge: .trailing, allowsFullSwipe: false) { editActions(chat) }
    }

    private func pin(_ chat: AgentChat) -> some View {
        Button { choose("pin", chat.id) } label: {
            Label(chat.pinned ? "Unpin" : "Pin", systemImage: chat.pinned ? "pin.slash" : "pin")
        }
        .disabled(agent.loadingHistory)
    }

    @ViewBuilder private func editActions(_ chat: AgentChat) -> some View {
        Button { choose("rename", chat.id) } label: {
            Label("Rename", systemImage: "pencil")
        }
        Button(role: .destructive) { choose("delete", chat.id) } label: {
            Label("Delete", systemImage: "trash")
        }
        .disabled(agent.state.busy && agent.state.thread == chat.id)
    }

    private var accountBar: some View {
        HStack(spacing: 12) {
            Button { choose("account") } label: {
                HStack(spacing: 14) {
                    icon("person.crop.circle")
                    Text("Your kitchen").font(.headline)
                }
                .frame(maxWidth: .infinity, minHeight: 44, alignment: .leading)
                .contentShape(Rectangle())
            }
            Button { choose("settings") } label: {
                Image(systemName: "gearshape").font(.title3).frame(width: 44, height: 44)
            }
            .accessibilityLabel("Settings")
        }
        .buttonStyle(.plain)
        .padding(.leading, 22)
        .padding(.trailing, 12)
        .padding(.vertical, 8)
    }

    private func choose(_ action: String, _ value: String = "") {
        searching = false
        selection.toggle()
        agent.perform(action, value)
    }
}
