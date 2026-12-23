import SwiftUI
import Vision
import VisionKit

/// Document camera images stay in memory. Only reviewed text goes into a form.
struct Camera: UIViewControllerRepresentable {
    let finish: (Result<String, Error>?) -> Void

    func makeCoordinator() -> Coordinator { Coordinator(finish) }

    func makeUIViewController(context: Context) -> VNDocumentCameraViewController {
        let camera = VNDocumentCameraViewController()
        camera.delegate = context.coordinator
        return camera
    }

    func updateUIViewController(_ camera: VNDocumentCameraViewController, context: Context) {}

    final class Coordinator: NSObject, VNDocumentCameraViewControllerDelegate {
        private let finish: (Result<String, Error>?) -> Void
        init(_ finish: @escaping (Result<String, Error>?) -> Void) { self.finish = finish }

        func documentCameraViewControllerDidCancel(_ controller: VNDocumentCameraViewController) { finish(nil) }

        func documentCameraViewController(_ controller: VNDocumentCameraViewController, didFailWithError error: Error) {
            finish(.failure(error))
        }

        func documentCameraViewController(_ controller: VNDocumentCameraViewController, didFinishWith scan: VNDocumentCameraScan) {
            guard scan.pageCount <= 8 else {
                finish(.failure(KitchenIssue(message: "Scan up to eight pages at a time.")))
                return
            }
            let pages = (0..<scan.pageCount).compactMap { scan.imageOfPage(at: $0).cgImage }
            DispatchQueue.global(qos: .userInitiated).async { [weak self] in
                let result = Result<String, Error> {
                    var lines = [String]()
                    for page in pages {
                        let recognition = VNRecognizeTextRequest()
                        recognition.recognitionLevel = .accurate
                        recognition.usesLanguageCorrection = true
                        recognition.automaticallyDetectsLanguage = true
                        try VNImageRequestHandler(cgImage: page, options: [:]).perform([recognition])
                        lines += recognition.results?.compactMap { $0.topCandidates(1).first?.string } ?? []
                    }
                    guard !lines.isEmpty else {
                        throw KitchenIssue(message: "No printed text found. Try better light or paste the text.")
                    }
                    return lines.joined(separator: "\n")
                }
                DispatchQueue.main.async { self?.finish(result) }
            }
        }
    }
}

enum Receipt {
    /// A reversible suggestion. Anyone can switch back to the raw scan.
    static func suggested(_ raw: String) -> String {
        raw.components(separatedBy: .newlines).compactMap { line -> String? in
            let cleaned = line.replacingOccurrences(of: #"(\s+|\s*\$)\d+[.,]\d\d\s*[A-Z]?\s*$"#,
                with: "", options: .regularExpression).trimmingCharacters(in: .whitespacesAndNewlines)
            guard cleaned.rangeOfCharacter(from: .letters) != nil,
                  cleaned.range(of: #"(?i)^(subtotal|total|balance|tax|visa|amex|change|cash|credit|debit|mastercard|phone|cashier|thank you|payment|card|auth|receipt|date|address)\b"#,
                                   options: .regularExpression) == nil else { return nil }
            return cleaned
        }.joined(separator: "\n")
    }
}

struct ScanReview: View {
    @ObservedObject var kitchen: KitchenModel
    let kind: Capture.Kind
    @Environment(\.dismiss) private var dismiss
    @State private var camera = false
    @State private var started = false
    @State private var text = ""
    @State private var original = ""
    @State private var problem = ""
    @State private var sending = false
    @State private var discard = false
    @FocusState private var editing: Bool
    private var draft: Capture { Capture(kind: kind, text: text) }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextEditor(text: $text)
                        .focused($editing)
                        .frame(minHeight: 198)
                        .disabled(sending)
                        .accessibilityLabel("Recognized text")
                    if kind == .receipt && !original.isEmpty {
                        Menu {
                            Button("Suggest grocery lines") { text = Receipt.suggested(original) }
                            Button("Use original text") { text = original }
                        } label: {
                            Label("Receipt text", systemImage: "text.alignleft")
                        }.disabled(sending)
                    }
                    if !problem.isEmpty { Text(problem).foregroundStyle(.red) }
                    if VNDocumentCameraViewController.isSupported {
                        Button { editing = false; camera = true } label: {
                            Label(text.isEmpty ? "Scan pages" : "Scan more pages", systemImage: "doc.text.viewfinder")
                        }.disabled(sending)
                    } else {
                        Text("Scanning isn't available on this device. Type or paste your text here.")
                    }
                } header: {
                    Text(kind == .receipt ? "One item per line" : "Recipe text")
                } footer: {
                    Text("Scanned on this iPhone. Check amounts and remove personal or payment details before continuing.")
                }
            }
            .scrollDismissesKeyboard(.interactively)
            .navigationTitle(kind == .receipt ? "Read a receipt" : "Read a recipe")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel") {
                        if text.isEmpty { dismiss() } else { discard = true }
                    }.disabled(sending)
                }
                ToolbarItemGroup(placement: .keyboard) {
                    Spacer()
                    Button("Done") { editing = false }
                }
            }
            .interactiveDismissDisabled(!text.isEmpty || sending)
            .confirmationDialog("Discard your text?", isPresented: $discard, titleVisibility: .visible) {
                Button("Discard", role: .destructive) { dismiss() }
                Button("Keep editing", role: .cancel) {}
            }
            .safeAreaInset(edge: .bottom) {
                Button(kind == .receipt ? "Review in pantry" : "Review as a recipe") {
                    editing = false
                    sending = true
                    Task { @MainActor in
                        defer { sending = false }
                        do { try await kitchen.importItem(draft) }
                        catch { problem = error.localizedDescription }
                    }
                }.buttonStyle(ArbyAction())
                    .disabled(!draft.valid || sending)
                    .padding().background(.regularMaterial)
            }
            .onAppear {
                if !started { started = true; camera = VNDocumentCameraViewController.isSupported }
            }
            .fullScreenCover(isPresented: $camera) {
                Camera { result in
                    camera = false
                    guard let result else { return }
                    switch result {
                    case .success(let recognized):
                        let lines = kind == .receipt ? Receipt.suggested(recognized) : recognized
                        let prefix = text.isEmpty ? "" : text + "\n"
                        original = original.isEmpty ? prefix + recognized : original + "\n" + recognized
                        text = prefix + (lines.isEmpty ? recognized : lines)
                        problem = ""
                    case .failure(let error):
                        problem = error.localizedDescription
                    }
                }.ignoresSafeArea()
            }
        }
    }
}
