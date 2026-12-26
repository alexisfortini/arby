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
    @Environment(\.dismiss) private var dismiss
    @Environment(\.dynamicTypeSize) private var typeSize
    @FocusState private var searching: Bool
    @State private var query = ""
    @State private var selection = false

    private var filter: String { query.trimmingCharacters(in: .whitespacesAndNewlines) }
    private var showingSearch: Bool { searching || !query.isEmpty }

    var body: some View {
        NavigationStack {
            List {
                Section {
                    destination("New chat", icon: "square.and.pencil", action: "new")
                    searchField
                    if !showingSearch {
                        destination("Plan", icon: "calendar")
                        destination("Recipes", icon: "book")
                        destination("Pantry", icon: "carrot")
                        destination("Shop", icon: "basket")
                        destination("Cook", icon: "frying.pan")
                    }
                }
                .listRowSeparator(.hidden)
                .listRowInsets(EdgeInsets(top: 2, leading: 22, bottom: 2, trailing: 18))
                history
            }
            .listStyle(.plain)
            .scrollDismissesKeyboard(.interactively)
            .navigationTitle("Kitchen and chats")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button { dismiss() } label: {
                        Label("Close", systemImage: "xmark").foregroundStyle(.primary)
                    }
                }
            }
            .safeAreaInset(edge: .bottom, spacing: 0) {
                if !showingSearch { accountBar }
            }
        }
        .presentationDetents([.large])
        .presentationDragIndicator(.visible)
        .sensoryFeedback(.selection, trigger: selection)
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
        HStack(spacing: 14) {
            HStack(spacing: 14) {
                icon("magnifyingglass")
                TextField("Search chats", text: $query,
                          prompt: Text("Search chats").foregroundColor(.primary))
                    .font(.body.weight(.medium))
                    .autocorrectionDisabled()
                    .textInputAutocapitalization(.never)
                    .submitLabel(.search)
                    .focused($searching)
                    .onSubmit { searching = false }
            }
            .frame(minHeight: 44)
            .contentShape(Rectangle())
            .onTapGesture { searching = true }
            if showingSearch {
                Button {
                    query = ""
                    searching = false
                } label: {
                    Image(systemName: "xmark.circle.fill")
                        .foregroundStyle(.secondary)
                        .frame(width: 44, height: 44)
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Close search")
            }
        }
    }

    @ViewBuilder private var history: some View {
        let term = filter
        let matches = agent.history.filter { term.isEmpty || $0.title.localizedStandardContains(term) }
        if !agent.historyError.isEmpty {
            HStack {
                Text(agent.historyError).foregroundStyle(.secondary)
                Spacer()
                Button("Retry") { agent.loadHistory() }.disabled(agent.loadingHistory)
            }
            .listRowSeparator(.hidden)
        }
        if !matches.isEmpty {
            chats("Pinned", rows: matches.filter(\.pinned))
            chats("Recent", rows: matches.filter { !$0.pinned })
        } else if agent.loadingHistory {
            ProgressView("Loading chats").frame(maxWidth: .infinity).listRowSeparator(.hidden)
        } else if agent.historyError.isEmpty {
            Text(term.isEmpty ? "No chats yet" : "No matching chats")
                .foregroundStyle(.secondary)
                .frame(maxWidth: .infinity, minHeight: 60)
                .listRowSeparator(.hidden)
        }
    }

    @ViewBuilder private func chats(_ title: String, rows: [AgentChat]) -> some View {
        if !rows.isEmpty {
            Section {
                ForEach(rows) { chat in
                    chatRow(chat)
                }
            } header: {
                Text(title).textCase(nil)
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
        .background(.regularMaterial)
    }

    private func choose(_ action: String, _ value: String = "") {
        searching = false
        selection.toggle()
        agent.perform(action, value)
    }
}
