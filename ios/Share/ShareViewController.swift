import SwiftUI
import UIKit
import UniformTypeIdentifiers

@MainActor
final class ShareViewController: UIViewController {
    private let draft = ShareDraft()

    override func viewDidLoad() {
        super.viewDidLoad()
        let editor = ShareEditor(draft: draft, cancel: { [weak self] in
            self?.extensionContext?.cancelRequest(withError: CocoaError(.userCancelled))
        }, save: { [weak self] in self?.save() })
        let child = UIHostingController(rootView: editor)
        addChild(child)
        child.view.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(child.view)
        NSLayoutConstraint.activate([
            child.view.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            child.view.topAnchor.constraint(equalTo: view.topAnchor),
            child.view.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            child.view.bottomAnchor.constraint(equalTo: view.bottomAnchor)
        ])
        child.didMove(toParent: self)
        loadSelection()
    }

    private func loadSelection() {
        let inputs = extensionContext?.inputItems.compactMap { $0 as? NSExtensionItem } ?? []
        let providers = inputs.flatMap { $0.attachments ?? [] }
        for type in [UTType.url, .plainText] {
            guard let source = providers.first(where: { $0.hasItemConformingToTypeIdentifier(type.identifier) }) else {
                continue
            }
            source.loadItem(forTypeIdentifier: type.identifier, options: nil) { [weak self] item, _ in
                let text = (item as? URL)?.absoluteString ?? (item as? String)
                    ?? (item as? Data).flatMap { String(data: $0, encoding: .utf8) } ?? ""
                Task { @MainActor in
                    self?.draft.item = Capture(kind: type == .url ? .link : .text, text: text)
                    self?.draft.loading = false
                    if text.isEmpty { self?.draft.error = "Couldn’t read the selection. Paste the text below." }
                }
            }
            return
        }
        draft.loading = false
        draft.error = "Choose a recipe link or some text to share."
    }

    private func save() {
        guard draft.item.valid else { return }
        do {
            try KitchenFiles.keep(draft.item)
            extensionContext?.completeRequest(returningItems: nil, completionHandler: nil)
        } catch {
            draft.error = "Couldn’t save on this iPhone. Copy the text and paste it into Arby."
        }
    }
}

private final class ShareDraft: ObservableObject {
    @Published var item = Capture(kind: .text, text: "")
    @Published var loading = true
    @Published var error = ""
}

private struct ShareEditor: View {
    @ObservedObject var draft: ShareDraft
    let cancel: () -> Void
    let save: () -> Void

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    if draft.loading {
                        ProgressView("Reading your selection")
                    } else {
                        TextEditor(text: $draft.item.text)
                            .frame(minHeight: 150)
                            .accessibilityLabel("Recipe text or link")
                            .autocorrectionDisabled()
                            .textInputAutocapitalization(.never)
                    }
                    if !draft.error.isEmpty { Text(draft.error).foregroundStyle(.red) }
                    if !draft.loading && !draft.item.valid {
                        Text(draft.item.kind == .link ? "Use an HTTP or HTTPS recipe link." :
                                "Keep up to 60,000 characters.").foregroundStyle(.secondary)
                    }
                } header: {
                    Text(draft.item.kind == .link ? "Recipe link" : "Recipe text")
                } footer: {
                    Text("This goes to Shared with Arby on this iPhone. Open Arby to review it before adding it to a kitchen.")
                }
            }
            .navigationTitle("Save to Arby")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Cancel", action: cancel) }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save", action: save).disabled(!draft.item.valid || draft.loading)
                }
            }
        }.tint(Color(red: 0.77, green: 0.23, blue: 0.09))
    }
}
