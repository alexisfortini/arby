import SwiftUI
import UIKit

@main
struct RBKitchenApp: App {
    var body: some Scene {
        WindowGroup { KitchenRoot() }
    }
}

let arbyGradient = LinearGradient(
    colors: [Color(red: 1, green: 0.337, blue: 0.376), Color(red: 1, green: 0.529, blue: 0.212)],
    startPoint: .leading, endPoint: .trailing)

struct ArbyAction: ButtonStyle {
    @Environment(\.isEnabled) private var enabled

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.headline)
            .foregroundStyle(.black)
            .multilineTextAlignment(.center)
            .padding(.horizontal, 18).padding(.vertical, 12)
            .frame(maxWidth: .infinity, minHeight: 50)
            .background(arbyGradient, in: RoundedRectangle(cornerRadius: 22, style: .continuous))
            .opacity(enabled ? (configuration.isPressed ? 0.77 : 1) : 0.48)
    }
}

private struct Wordmark: View {
    var body: some View {
        Text("Arby").font(.largeTitle.weight(.heavy)).tracking(-1.5)
            .foregroundStyle(arbyGradient)
    }
}

struct KitchenRoot: View {
    @StateObject private var kitchen = KitchenModel()
    @State private var returning = false
    @Environment(\.scenePhase) private var phase
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        ZStack {
            KitchenSurface(kitchen: kitchen, agent: kitchen.agent)
                .accessibilityHidden(kitchen.opening || kitchen.offline || phase == .background)
            if kitchen.offline || Site.base == nil {
                ConnectionCard(kitchen: kitchen)
            } else if kitchen.opening {
                ZStack {
                    Color("KitchenBackground").ignoresSafeArea()
                    VStack(spacing: 18) {
                        Wordmark()
                        ProgressView().tint(.secondary)
                    }.accessibilityElement(children: .ignore).accessibilityLabel("Opening Arby")
                }
                .transition(.opacity)
            }
            if phase == .background {
                Color("KitchenBackground").ignoresSafeArea()
                Wordmark()
            }
        }
        .animation(reduceMotion ? nil : .easeOut(duration: 0.16), value: kitchen.opening)
        .onChange(of: phase) { _, next in
            if next == .background { returning = true }
            if next == .active {
                kitchen.readInbox(offer: true)
                if returning { kitchen.agent.foreground() }
                returning = false
            }
        }
        .sheet(item: $kitchen.panel, onDismiss: kitchen.didDismiss) { panel in
            switch panel {
            case .offline: OfflineList(kitchen: kitchen)
            case .inbox:
                Inbox(kitchen: kitchen)
                    .presentationDetents(kitchen.inbox.count > 3 ? [.large] : [.medium, .large])
                    .presentationDragIndicator(.visible)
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
        .preferredColorScheme(kitchen.appearance)
    }
}

private struct ConnectionCard: View {
    @ObservedObject var kitchen: KitchenModel

    var body: some View {
        GeometryReader { space in
            ScrollView {
                VStack(spacing: 22) {
                    Wordmark()
                    VStack(spacing: 8) {
                        Text(Site.base == nil ? "Kitchen unavailable" : "Couldn’t connect")
                            .font(.title2.bold()).accessibilityAddTraits(.isHeader)
                        Text(Site.base == nil ? "Please check your app version with the developer." :
                                "Check your connection and try again.")
                            .foregroundStyle(.secondary)
                    }
                    VStack(spacing: 8) {
                        if Site.base != nil {
                            Button("Try again") { kitchen.reopen() }.buttonStyle(ArbyAction())
                        }
                        if kitchen.checklist != nil {
                            Button { kitchen.panel = .offline } label: {
                                Label("Saved shopping list", systemImage: "basket").frame(minHeight: 44)
                            }
                        }
                        Button {
                            kitchen.readInbox(offer: false)
                            kitchen.panel = .inbox
                        } label: {
                            Label("Shared with Arby", systemImage: "tray").frame(minHeight: 44)
                        }
                    }
                    Text("iPhone \(Site.version) (\(Site.build))").font(.footnote).foregroundStyle(.secondary)
                }
                .multilineTextAlignment(.center)
                .frame(maxWidth: 370)
                .padding(24)
                .frame(maxWidth: .infinity, minHeight: space.size.height)
            }
            .scrollBounceBehavior(.basedOnSize)
        }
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
                                .swipeActions(allowsFullSwipe: false) {
                                    Button("Delete", role: .destructive) { kitchen.remove(item) }
                                        .disabled(busy)
                                }
                            }
                        } footer: {
                            Text(kitchen.offline ? "Your items are on this iPhone. Reconnect to review them." :
                                "Tap an item to review it before saving.")
                        }
                    }
                }
            }
            .navigationTitle("Shared with Arby")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    if busy { ProgressView().accessibilityLabel("Opening item") }
                    else { Button("Done") { dismiss() } }
                }
            }
            .interactiveDismissDisabled(busy)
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
