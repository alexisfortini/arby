#if DEBUG
import StoreKit
import SwiftUI

/// Xcode-only fixture. Never grants an account entitlement or accepts a live purchase.
struct StoreLab: View {
    @Environment(\.dismiss) private var dismiss
    @State private var products: [Product] = []
    @State private var subscription = ""
    @State private var message = "Checking the Xcode StoreKit environment…"
    @State private var busy = false

    private let ids = ["rb.plus.monthly", "rb.plus.annual", "rb.plus.personal"]

    var body: some View {
        NavigationStack {
            List {
                Section {
                    Label("Local simulation", systemImage: "testtube.2")
                        .font(.headline)
                    Text("All kitchen features stay available. This screen tests subscription choices in Xcode.")
                    Text(message).foregroundStyle(.secondary)
                }
                if !products.isEmpty {
                    Section("Arby Pro") {
                        ForEach(products, id: \.id) { product in
                            Button {
                                Task { await buy(product) }
                            } label: {
                                VStack(alignment: .leading, spacing: 6) {
                                    Text(product.displayName).font(.headline)
                                    Text(product.description).font(.subheadline)
                                    Text("\(product.displayPrice) per \(product.id == ids[1] ? "year" : "month")")
                                        .font(.body.weight(.semibold))
                                    if subscription == product.id { Label("Active", systemImage: "checkmark.circle.fill") }
                                }.padding(.vertical, 5)
                            }.disabled(busy || subscription == product.id)
                        }
                        Button("Restore test purchases") {
                            Task {
                                do {
                                    try await requireXcode()
                                    try await AppStore.sync()
                                    await refresh()
                                } catch { message = "Couldn’t restore local purchases." }
                            }
                        }.disabled(busy)
                    }
                }
            }
            .navigationTitle("Test subscriptions")
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } } }
            .task {
                do {
                    try await requireXcode()
                    products = try await Product.products(for: ids).sorted { $0.price < $1.price }
                    if products.isEmpty { message = "Choose RBTest.storekit in the Run scheme." }
                    else { await refresh() }
                } catch { message = "Disabled outside Xcode. Select RBTest.storekit in the Debug scheme." }
            }
            .task {
                for await result in StoreKit.Transaction.updates {
                    if case .verified(let transaction) = result, transaction.environment == .xcode,
                       ids.contains(transaction.productID) {
                        await transaction.finish()
                        await refresh()
                    }
                }
            }
        }
    }

    private func requireXcode() async throws {
        guard case .verified(let app) = try await AppTransaction.shared, app.environment == .xcode else {
            throw KitchenIssue(message: "Local store required.")
        }
    }

    private func buy(_ product: Product) async {
        busy = true
        defer { busy = false }
        do {
            try await requireXcode()
            let result = try await product.purchase()
            switch result {
            case .success(let verification):
                guard case .verified(let transaction) = verification, transaction.environment == .xcode else {
                    message = "Couldn’t verify a local transaction."
                    return
                }
                await transaction.finish()
                await refresh()
            case .pending: message = "Waiting for approval."
            case .userCancelled: message = "Cancelled."
            default: message = "Couldn’t verify a local transaction."
            }
        } catch { message = "Check your Xcode StoreKit configuration." }
    }

    private func refresh() async {
        var active = ""
        for await result in StoreKit.Transaction.currentEntitlements {
            if case .verified(let transaction) = result, transaction.environment == .xcode,
               transaction.revocationDate == nil, !transaction.isUpgraded, ids.contains(transaction.productID) {
                active = transaction.productID
            }
        }
        subscription = active
        message = active.isEmpty ? "No active test subscription." : "Active in the Xcode store. No account changes."
    }
}
#endif
