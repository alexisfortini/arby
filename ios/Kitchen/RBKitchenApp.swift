import SwiftUI
import UIKit

@main
struct RBKitchenApp: App {
    var body: some Scene {
        WindowGroup { KitchenRoot() }
    }
}

struct KitchenRoot: View {
    @StateObject private var kitchen = KitchenModel()
    @Environment(\.scenePhase) private var phase

    var body: some View {
        ZStack {
            Color("KitchenBackground").ignoresSafeArea()
            KitchenWebView(kitchen: kitchen).ignoresSafeArea(.container)
            if kitchen.offline || Site.base == nil {
                ConnectionCard(kitchen: kitchen)
            } else if !kitchen.ready {
                ProgressView().accessibilityLabel("Opening Arby")
                    .allowsHitTesting(false)
            }
            if phase == .background {
                Color("KitchenBackground").ignoresSafeArea()
                Text("Arby").font(.largeTitle.bold()).foregroundStyle(LinearGradient(colors: [Color(red: 1, green: 0.337, blue: 0.376), Color(red: 1, green: 0.529, blue: 0.212)], startPoint: .leading, endPoint: .trailing))
            }
        }
        .onChange(of: phase) { _, next in
            if next == .active { kitchen.readInbox(offer: true) }
        }
        .sheet(item: $kitchen.panel, onDismiss: kitchen.didDismiss) { panel in
            switch panel {
            case .offline: OfflineList(kitchen: kitchen)
            case .inbox: Inbox(kitchen: kitchen)
            case .recipe: ScanReview(kitchen: kitchen, kind: .text)
            case .receipt: ScanReview(kitchen: kitchen, kind: .receipt)
            case .export:
                if let file = kitchen.exportURL { ShareActivity(items: [file]) }
            case .share: ShareActivity(items: [kitchen.sharedText])
            #if DEBUG
            case .storeLab: StoreLab()
            #endif
            }
        }
        .alert("Arby", isPresented: Binding(get: { kitchen.notice != nil },
            set: { if !$0 { kitchen.notice = nil } })) {
            Button("OK") { kitchen.notice = nil }
        } message: { Text(kitchen.notice ?? "") }
    }
}

private struct ConnectionCard: View {
    @ObservedObject var kitchen: KitchenModel

    var body: some View {
        VStack(spacing: 20) {
            Image(systemName: "basket.fill").font(.system(size: 46)).foregroundStyle(Color.accentColor)
            Text(Site.base == nil ? "Choose your Arby host" : "You’re offline")
                .font(.largeTitle.weight(.semibold))
            Text(Site.base == nil ? "Configure your HTTPS kitchen in Config/Release.xcconfig." :
                 "Reconnect to see your latest changes. You can still review items saved on this iPhone.")
                .multilineTextAlignment(.center).foregroundStyle(.secondary)
            Button("Try again") { kitchen.load() }.buttonStyle(.borderedProminent).disabled(Site.base == nil)
            if kitchen.checklist != nil {
                Button("Open saved shopping list") { kitchen.panel = .offline }
            }
            Button("Shared with Arby") {
                kitchen.readInbox(offer: false)
                kitchen.panel = .inbox
            }
        }.padding(28).frame(maxWidth: .infinity, maxHeight: .infinity)
            .background(Color("KitchenBackground").ignoresSafeArea())
    }
}

private struct Inbox: View {
    @ObservedObject var kitchen: KitchenModel
    @Environment(\.dismiss) private var dismiss
    @State private var problem = ""
    @State private var busy = false

    var body: some View {
        NavigationStack {
            Group {
                if kitchen.inbox.isEmpty {
                    ContentUnavailableView("No recipes waiting", systemImage: "tray",
                        description: Text("In Safari, share a recipe link or selected text with Arby."))
                } else {
                    List {
                        if !problem.isEmpty { Text(problem).foregroundStyle(.red) }
                        Section {
                            ForEach(kitchen.inbox) { item in
                                Button {
                                    busy = true
                                    Task { @MainActor in
                                        defer { busy = false }
                                        do { try await kitchen.importItem(item) }
                                        catch { problem = error.localizedDescription }
                                    }
                                } label: {
                                    HStack(spacing: 14) {
                                        Image(systemName: item.kind == .link ? "link" : "doc.text")
                                        VStack(alignment: .leading, spacing: 3) {
                                            Text(item.title).lineLimit(2).foregroundStyle(.primary)
                                            Text(item.created.formatted(date: .abbreviated, time: .shortened))
                                                .font(.caption).foregroundStyle(.secondary)
                                        }
                                        Spacer()
                                        Image(systemName: "chevron.right").foregroundStyle(.tertiary)
                                    }.padding(.vertical, 6)
                                }.disabled(busy || kitchen.offline)
                                .swipeActions {
                                    Button("Delete", role: .destructive) { kitchen.remove(item) }
                                }
                            }
                        } footer: {
                            Text("These items stay on this iPhone. Tap one to move it to a review form. You decide whether to import and save it.")
                        }
                    }
                }
            }
            .navigationTitle("Shared with Arby")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } } }
        }
    }
}

private struct ShareActivity: UIViewControllerRepresentable {
    let items: [Any]

    func makeUIViewController(context: Context) -> UIActivityViewController {
        UIActivityViewController(activityItems: items, applicationActivities: nil)
    }

    func updateUIViewController(_ view: UIActivityViewController, context: Context) {}
}
