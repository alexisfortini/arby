import ImageIO
import PhotosUI
import SwiftUI
import Vision

/// The bridge owns the draft. Editing, pasting and dictation all use the same binding,
/// including when the user expands a recipe to edit it full screen.
@MainActor
struct AgentComposer: View {
    @ObservedObject var agent: AgentBridge
    @Environment(\.colorScheme) private var colors
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @Environment(\.accessibilityReduceTransparency) private var reduceTransparency
    @Environment(\.dynamicTypeSize) private var typeSize
    @Environment(\.verticalSizeClass) private var height
    @Environment(\.scenePhase) private var phase
    @FocusState private var focused: Bool
    @FocusState private var editingExpanded: Bool
    @State private var expanded = false
    @State private var choosingModel = false
    @State private var choosingPhoto = false
    @State private var photo: PhotosPickerItem?
    @State private var oversizedDraft: String?

    private static let limit = 60_000
    private var text: String { oversizedDraft ?? agent.text }
    private var hasText: Bool { !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }
    // Hardware keyboard shortcuts can outlive the hit-testing region under a sheet.
    private var canSend: Bool {
        phase == .active && agent.active && !agent.sidebar && !agent.state.modal &&
        !agent.state.webComposer && !agent.state.busy && !choosingModel && !choosingPhoto &&
        !expanded && photo == nil && oversizedDraft == nil && hasText
    }
    private var canExpand: Bool { text.utf16.count > 100 || text.contains("\n") }
    private var lineCount: Int { height == .compact || typeSize.isAccessibilitySize ? 2 : 5 }
    private var draft: Binding<String> {
        Binding(get: { text }, set: { value in
            // Preserve an oversized paste locally so it can be trimmed without losing the original.
            if value.utf16.count > Self.limit {
                oversizedDraft = value
            } else {
                oversizedDraft = nil
                agent.edit(value)
            }
        })
    }

    var body: some View {
        VStack(spacing: 4) {
            if agent.state.ingredients {
                HStack {
                    Label("Use these ingredients", systemImage: "carrot")
                        .font(.subheadline.weight(.medium))
                    Spacer()
                    Button { agent.perform("cancelIngredients") } label: {
                        tool("xmark")
                    }.accessibilityLabel("Cancel ingredient entry")
                }.padding(.leading, 10).disabled(agent.state.busy)
            }
            if let photo {
                PhotoTextAttachment(item: photo, draft: draft, limit: Self.limit) {
                    self.photo = nil
                }.disabled(agent.state.busy)
            }
            lengthWarning
            HStack(alignment: .top, spacing: 0) {
                TextField("", text: draft, prompt: Text(agent.state.placeholder), axis: .vertical)
                    .textFieldStyle(.plain)
                    .font(.body)
                    .lineLimit(1...lineCount)
                    .focused($focused)
                    .textInputAutocapitalization(.sentences)
                    .accessibilityLabel(agent.state.placeholder)
                    .accessibilityIdentifier("agent.draft")
                    .padding(.vertical, 10)
                    .frame(minHeight: 44)
                if canExpand {
                    Button {
                        dismissKeyboard()
                        expanded = true
                    } label: { tool("arrow.up.left.and.arrow.down.right") }
                        .accessibilityLabel("Expand draft")
                } else if focused {
                    Button { dismissKeyboard() } label: { tool("keyboard.chevron.compact.down") }
                        .accessibilityLabel("Hide keyboard")
                }
            }
            .padding(.leading, 11)
            .padding(.trailing, focused || canExpand ? 0 : 11)
            .disabled(agent.state.busy)
            HStack(spacing: 4) {
                // Some quick actions submit immediately. Resolve a pending photo first.
                addMenu.disabled(agent.state.busy || photo != nil || oversizedDraft != nil)
                modelButton
                Spacer(minLength: 0)
                Button { open("preferences") } label: { tool("slider.horizontal.3") }
                    .accessibilityLabel("Preferences")
                primaryAction
            }
        }
        .buttonStyle(.plain)
        .padding(8)
        .background {
            let shape = RoundedRectangle(cornerRadius: 30, style: .continuous)
            Group {
                if reduceTransparency {
                    shape.fill(Color(uiColor: .secondarySystemBackground))
                } else {
                    shape.fill(.regularMaterial)
                }
            }
            .shadow(color: .black.opacity(colors == .dark ? 0.12 : 0.055), radius: 10, y: 3)
            shape.strokeBorder(.primary.opacity(colors == .dark ? 0.14 : 0.09), lineWidth: 0.75)
        }
        .animation(reduceMotion ? nil : .snappy(duration: 0.2), value: photo != nil)
        .sensoryFeedback(.selection, trigger: agent.state.model)
        .onChange(of: focused) { _, value in
            if agent.focused != value { agent.focused = value }
        }
        .onChange(of: agent.focused, initial: true) { _, value in focused = value }
        .onChange(of: agent.state.busy) { _, busy in
            if busy { dismissKeyboard() }
        }
        .onChange(of: agent.state.thread) { _, _ in
            photo = nil
            oversizedDraft = nil
            expanded = false
            choosingPhoto = false
        }
        .photosPicker(isPresented: $choosingPhoto, selection: $photo, matching: .images)
        .sheet(isPresented: $choosingModel) { AgentModelPicker(agent: agent) }
        .fullScreenCover(isPresented: $expanded) {
            NavigationStack {
                VStack {
                    lengthWarning
                    TextEditor(text: draft)
                        .focused($editingExpanded)
                        .disabled(agent.state.busy)
                        .onAppear { editingExpanded = !agent.state.busy }
                        .font(.body)
                        .accessibilityLabel("Draft")
                        .scrollDismissesKeyboard(.interactively)
                }
                .padding(.horizontal)
                .navigationTitle("Edit draft")
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .confirmationAction) {
                        Button("Done") { expanded = false }
                    }
                }
            }
            .overlay {
                if phase != .active { Color("KitchenBackground").ignoresSafeArea() }
            }
        }
    }

    @ViewBuilder private var lengthWarning: some View {
        if oversizedDraft != nil {
            Text("Shorten to \(Self.limit.formatted()) characters before sending.")
                .font(.footnote).foregroundStyle(.red).padding(.horizontal, 10)
        }
    }

    private func tool(_ symbol: String) -> some View {
        Image(systemName: symbol)
            .font(.system(size: 19, weight: .medium))
            .foregroundStyle(.secondary)
            .frame(width: 44, height: 44)
            .contentShape(Rectangle())
    }

    private var addMenu: some View {
        Menu {
            Button {
                dismissKeyboard()
                choosingPhoto = true
            } label: {
                Label("Read text from photo", systemImage: "photo")
            }
            Button { open("scan") } label: {
                Label("Scan recipe", systemImage: "doc.text.viewfinder")
            }
            Button { open("quick") } label: {
                Label("More options", systemImage: "ellipsis.circle")
            }
        } label: {
            Image(systemName: "plus")
                .font(.system(size: 21, weight: .medium))
                .foregroundStyle(.primary)
                .frame(width: 44, height: 44)
                .contentShape(Rectangle())
        }.accessibilityLabel("Add")
    }

    private var modelButton: some View {
        Button {
            dismissKeyboard()
            choosingModel = true
        } label: {
            ViewThatFits(in: .horizontal) {
                HStack(spacing: 5) {
                    Text(agent.state.modelLabel).font(.subheadline.weight(.medium))
                    Image(systemName: "chevron.down").font(.caption2.weight(.semibold))
                }.fixedSize()
                Image(systemName: "cpu").font(.title3)
            }
            .foregroundStyle(.secondary)
            .frame(minWidth: 44, minHeight: 44)
            .contentShape(Rectangle())
        }
        .disabled(agent.state.models.isEmpty || agent.state.busy)
        .accessibilityLabel("Model and effort")
        .accessibilityValue(agent.state.modelLabel)
    }

    @ViewBuilder private var primaryAction: some View {
        if agent.state.busy {
            if agent.state.canStop {
                Button { agent.perform("stop") } label: { mainIcon("stop.fill") }
                    .accessibilityLabel("Stop response")
            } else {
                ProgressView().frame(width: 44, height: 44).accessibilityLabel("Working")
            }
        } else if !hasText && agent.state.voiceAvailable && photo == nil && oversizedDraft == nil {
            Button { open("voice") } label: { mainIcon("waveform") }
                .accessibilityLabel("Start live voice")
        } else {
            Button {
                guard canSend else { return }
                dismissKeyboard()
                agent.perform("send")
            } label: { mainIcon("arrow.up") }
            .keyboardShortcut(.return, modifiers: .command)
            .disabled(!canSend)
            .opacity(canSend ? 1 : 0.45)
            .accessibilityLabel("Send")
            .accessibilityIdentifier("agent.send")
        }
    }

    private func mainIcon(_ symbol: String) -> some View {
        Image(systemName: symbol)
            .font(.system(size: 21, weight: .semibold))
            .foregroundStyle(.black)
            .frame(width: 44, height: 44)
            .background(arbyGradient, in: Circle())
            .contentShape(Circle())
    }

    private func dismissKeyboard() {
        focused = false
        agent.focused = false
    }

    private func open(_ action: String) {
        dismissKeyboard()
        agent.perform(action)
    }
}

@MainActor
private struct AgentModelPicker: View {
    @ObservedObject var agent: AgentBridge
    @Environment(\.dismiss) private var dismiss
    @Environment(\.dynamicTypeSize) private var typeSize

    var body: some View {
        NavigationStack {
            List(agent.state.models) { model in
                Button { agent.perform("model", model.id) } label: {
                    HStack {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(model.name)
                            if !model.provider.isEmpty {
                                Text(model.provider).font(.caption).foregroundStyle(.secondary)
                            }
                        }
                        Spacer()
                        if agent.state.model == model.id {
                            Image(systemName: "checkmark").foregroundStyle(Color.accentColor)
                        }
                    }.frame(minHeight: 44).contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(agent.state.model == model.id ? .isSelected : [])
            }
            .navigationTitle("Model")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") { dismiss() }
                }
            }
            .safeAreaInset(edge: .bottom, spacing: 0) {
                if agent.state.models.contains(where: { $0.id == agent.state.model && $0.supportsEffort }),
                   !agent.state.efforts.isEmpty {
                    VStack(alignment: .leading, spacing: 8) {
                        Text("Effort").font(.subheadline.weight(.semibold))
                        if typeSize.isAccessibilitySize || agent.state.efforts.count > 4 {
                            effort.pickerStyle(.menu)
                        } else {
                            effort.pickerStyle(.segmented)
                        }
                    }
                    .padding()
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(.regularMaterial)
                }
            }
        }
        .presentationDetents([.medium, .large])
        .presentationDragIndicator(.visible)
    }

    private var effort: some View {
        Picker("Effort", selection: Binding(
            get: { agent.state.effort },
            set: { agent.perform("effort", $0) }
        )) {
            ForEach(agent.state.efforts, id: \.self) { level in
                Text(level.capitalized).tag(level)
            }
        }
    }
}

/// Photos are never attached to an outgoing request. Only the text the user
/// reviews and inserts enters the draft. Release the image on removal or thread change.
@MainActor
private struct PhotoTextAttachment: View {
    let item: PhotosPickerItem
    @Binding var draft: String
    let limit: Int
    let remove: () -> Void
    @Environment(\.scenePhase) private var phase
    @State private var preview: CGImage?
    @State private var recognized = ""
    @State private var problem = ""
    @State private var reviewing = false
    @State private var inserted = false
    private var insertion: String {
        let text = recognized.trimmingCharacters(in: .whitespacesAndNewlines)
        return draft.isEmpty ? text : draft + "\n" + text
    }

    var body: some View {
        HStack {
            if let preview {
                Button { reviewing = true } label: {
                    HStack {
                        Image(decorative: preview, scale: 1)
                            .resizable().scaledToFill().frame(width: 38, height: 38)
                            .clipShape(RoundedRectangle(cornerRadius: 8))
                        Text("Review photo text").fontWeight(.medium)
                        Image(systemName: "chevron.right").font(.caption)
                    }.frame(minHeight: 44)
                }
            } else if !problem.isEmpty {
                Text(problem).foregroundStyle(.red)
            } else {
                ProgressView()
                Text("Reading photo…")
            }
            Spacer()
            Button(action: remove) {
                Image(systemName: "xmark.circle.fill").foregroundStyle(.secondary)
                    .frame(width: 44, height: 44).contentShape(Rectangle())
            }.accessibilityLabel("Remove photo")
        }
        .font(.subheadline)
        .padding(.leading, 10)
        .task(id: item) {
            guard preview == nil else { return }
            do {
                guard let data = try await item.loadTransferable(type: Data.self), data.count <= 18_000_000 else {
                    throw KitchenIssue(message: "Choose a photo under 18 MB.")
                }
                try Task.checkCancellation()
                let result = try await Task.detached(priority: .userInitiated) {
                    try Self.read(data)
                }.value
                try Task.checkCancellation()
                recognized = result.text
                preview = result.image
            } catch {
                guard !Task.isCancelled else { return }
                problem = (error as? KitchenIssue)?.message ?? "Couldn’t read this photo. Try another."
            }
        }
        .sheet(isPresented: $reviewing, onDismiss: {
            if inserted { remove() }
        }) {
            NavigationStack {
                VStack(alignment: .leading) {
                    Text("Check amounts and remove any private details.")
                        .font(.footnote).foregroundStyle(.secondary)
                    TextEditor(text: $recognized)
                        .accessibilityLabel("Text from photo")
                        .scrollDismissesKeyboard(.interactively)
                    if insertion.utf16.count > limit {
                        Text("Shorten the combined draft to \(limit.formatted()) characters.")
                            .font(.footnote).foregroundStyle(.red)
                    }
                }
                .padding()
                .navigationTitle("Photo text")
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .cancellationAction) {
                        Button("Close") { reviewing = false }
                    }
                    ToolbarItem(placement: .confirmationAction) {
                        Button("Insert") {
                            guard !inserted else { return }
                            draft = insertion
                            inserted = true
                            reviewing = false
                        }.disabled(recognized.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ||
                                   insertion.utf16.count > limit)
                    }
                }
            }
            .overlay {
                if phase != .active { Color("KitchenBackground").ignoresSafeArea() }
            }
        }
    }

    nonisolated private static func read(_ data: Data) throws -> (text: String, image: CGImage) {
        let options: [CFString: Any] = [
            kCGImageSourceCreateThumbnailFromImageAlways: true,
            kCGImageSourceCreateThumbnailWithTransform: true,
            kCGImageSourceThumbnailMaxPixelSize: 2250
        ]
        guard let source = CGImageSourceCreateWithData(data as CFData, nil),
              let image = CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary) else {
            throw KitchenIssue(message: "Choose a readable photo.")
        }
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.usesLanguageCorrection = true
        request.automaticallyDetectsLanguage = true
        try VNImageRequestHandler(cgImage: image, options: [:]).perform([request])
        let lines = request.results?.compactMap { $0.topCandidates(1).first?.string } ?? []
        guard !lines.isEmpty else {
            throw KitchenIssue(message: "No printed text found. Try better light or paste the text.")
        }
        return (lines.joined(separator: "\n"), image)
    }
}
