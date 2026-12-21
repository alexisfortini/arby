import Foundation
import SwiftUI

enum ShoppingPeriod: String, CaseIterable {
    case today = "0"
    case threeDays = "2"
    case week = "6"
    case fortnight = "14"
    case upcoming = "all"
    case personal = "custom"

    static func choose(_ requested: String?, saved: String?) -> Self {
        Self(rawValue: requested ?? "") ?? Self(rawValue: saved ?? "") ?? .fortnight
    }

    var title: String {
        switch self {
        case .today: return "Today"
        case .threeDays: return "Next 3 days"
        case .week: return "Next 7 days"
        case .fortnight: return "Next 2 weeks"
        case .upcoming: return "All upcoming meals"
        case .personal: return "Only my own items"
        }
    }
}

struct GrocerySnapshot: Codable {
    struct Row: Codable, Identifiable {
        let id: String
        let name: String
        let version: String
        let checked: Bool
    }
    let scope: String
    let period: String
    let items: [Row]
    let editable: Bool
}

struct DeviceChecklist: Codable {
    let snapshot: GrocerySnapshot
    var saved = Date()
    private(set) var pending: [String: Bool] = [:]

    init(snapshot: GrocerySnapshot) { self.snapshot = snapshot }

    func isChecked(_ item: GrocerySnapshot.Row) -> Bool { pending[item.id] ?? item.checked }

    mutating func toggle(_ item: GrocerySnapshot.Row) {
        guard snapshot.editable else { return }
        let next = !isChecked(item)
        pending[item.id] = next == item.checked ? nil : next
    }

    var remaining: Int { snapshot.items.filter { !isChecked($0) }.count }

    var payload: [String: Any]? {
        guard !pending.isEmpty else { return nil }
        let changes = snapshot.items.compactMap { item -> [String: Any]? in
            guard let value = pending[item.id] else { return nil }
            return ["id": item.id, "checked": value, "version": item.version]
        }
        return ["scope": snapshot.scope, "changes": changes]
    }

    private static func location() throws -> URL {
        let root = try FileManager.default.url(for: .applicationSupportDirectory, in: .userDomainMask,
            appropriateFor: nil, create: true)
        let folder = try KitchenFiles.protectedFolder(root.appendingPathComponent("Checklist", isDirectory: true))
        return folder.appendingPathComponent("offline.json")
    }

    static func load() -> Self? {
        guard let data = try? Data(contentsOf: location()) else { return nil }
        return try? JSONDecoder().decode(Self.self, from: data)
    }

    static func remove() throws {
        let url = try location()
        if FileManager.default.fileExists(atPath: url.path) { try FileManager.default.removeItem(at: url) }
    }

    func save() throws {
        try JSONEncoder().encode(self).write(to: Self.location(), options: [.atomic, .completeFileProtection])
    }
}

struct OfflineList: View {
    @ObservedObject var kitchen: KitchenModel
    @Environment(\.dismiss) private var dismiss
    @State private var problem = ""
    @State private var busy = false
    @State private var remove = false
    @State private var hideDone = false

    var body: some View {
        NavigationStack {
            List {
                if !problem.isEmpty {
                    Section {
                        Text(problem).foregroundStyle(.red)
                        if kitchen.checklist?.pending.isEmpty == false && !kitchen.offline {
                            Button("Review online") { dismiss(); kitchen.load("/plan/grocery") }
                        }
                    }
                }
                if !kitchen.offline {
                    Section {
                        Picker("Save for", selection: $kitchen.period) {
                            ForEach(ShoppingPeriod.allCases, id: \.rawValue) { period in
                                Text(period.title).tag(period)
                            }
                        }.disabled(busy)
                    } footer: {
                        if let list = kitchen.checklist, list.snapshot.period != kitchen.period.rawValue {
                            Text("The current copy stays here until you save. Any pending checkmarks will sync first.")
                        }
                    }
                }
                if let list = kitchen.checklist {
                    Section {
                        VStack(alignment: .leading, spacing: 8) {
                            Text("\(list.remaining) left").font(.title.bold())
                            if let period = ShoppingPeriod(rawValue: list.snapshot.period) {
                                Text(period.title).foregroundStyle(.secondary)
                            }
                            ProgressView(value: Double(list.snapshot.items.count - list.remaining),
                                         total: Double(max(1, list.snapshot.items.count)))
                            Text("Saved \(list.saved.formatted(date: .abbreviated, time: .shortened))")
                                .font(.caption).foregroundStyle(.secondary)
                        }
                        Toggle("Hide checked", isOn: $hideDone)
                        if !list.snapshot.editable { Text("View-only kitchen").foregroundStyle(.secondary) }
                    }
                    Section("Groceries") {
                        if list.snapshot.items.isEmpty {
                            Text("Your list is empty.")
                        }
                        ForEach(list.snapshot.items) { item in
                            if !hideDone || !list.isChecked(item) {
                                Button {
                                    var updated = list
                                    updated.toggle(item)
                                    do {
                                        try updated.save()
                                        kitchen.checklist = updated
                                    } catch { problem = "Couldn’t save the checkmark on this device." }
                                } label: {
                                    HStack(alignment: .center, spacing: 12) {
                                        Image(systemName: list.isChecked(item) ? "checkmark.circle.fill" : "circle")
                                            .font(.title2)
                                            .accessibilityHidden(true)
                                        Text(item.name).strikethrough(list.isChecked(item))
                                            .foregroundStyle(list.isChecked(item) ? Color.secondary : Color.primary)
                                    }.frame(minHeight: 40)
                                }
                                .disabled(!list.snapshot.editable || busy)
                                .accessibilityValue(list.isChecked(item) ? "Checked" : "To buy")
                            }
                        }
                    }
                    Section {
                        ShareLink(item: list.snapshot.items.filter { !list.isChecked($0) }.map(\.name).joined(separator: "\n")) {
                            Label("Share remaining items", systemImage: "square.and.arrow.up")
                        }.disabled(list.remaining == 0)
                        Button("Remove from iPhone", role: .destructive) { remove = true }.disabled(busy)
                    } footer: {
                        Text("Your kitchen stays on the server. Unsynced checkmarks are only on this iPhone.")
                    }
                } else {
                    Section {
                        Label("Keep a copy for the store", systemImage: "basket")
                            .font(.headline)
                        Text("Save the current list and check items off without a signal. When you’re online, choose Sync to update your kitchen.")
                        Text("Anyone with access to this unlocked iPhone can see your copy. Remove it here when you’re done.")
                            .foregroundStyle(.secondary)
                    }
                }
            }
            .navigationTitle("On this iPhone")
            .toolbar {
                ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() }.disabled(busy) }
            }
            .interactiveDismissDisabled(busy)
            .safeAreaInset(edge: .bottom) {
                VStack(spacing: 8) {
                    if kitchen.offline {
                        Text("Reconnect to sync your checkmarks.").font(.footnote)
                    } else {
                        Button(action: sync) {
                            Group {
                                if busy { ProgressView() }
                                else if let list = kitchen.checklist {
                                    if list.snapshot.period != kitchen.period.rawValue {
                                        Text(list.pending.isEmpty ? "Save new range" : "Sync and save new range")
                                    } else {
                                        Text(list.pending.isEmpty ? "Refresh this list" : "Sync changes (\(list.pending.count))")
                                    }
                                } else { Text("Save on this iPhone") }
                            }.frame(maxWidth: .infinity, minHeight: 36)
                        }.buttonStyle(.borderedProminent).disabled(busy)
                    }
                }.padding().background(.regularMaterial)
            }
            .confirmationDialog("Remove this copy and unsynced checkmarks?", isPresented: $remove, titleVisibility: .visible) {
                Button("Remove copy", role: .destructive) {
                    do { try DeviceChecklist.remove(); kitchen.checklist = nil }
                    catch { problem = "Couldn’t remove this copy. Try again." }
                }
                Button("Cancel", role: .cancel) {}
            }
        }
    }

    private func sync() {
        guard !busy else { return }
        busy = true
        problem = ""
        Task { @MainActor in
            defer { busy = false }
            do {
                try await kitchen.refreshList()
            } catch { problem = error.localizedDescription }
        }
    }
}
