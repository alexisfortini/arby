import Foundation
import UserNotifications
import WebKit

/// One local request per timer. No recipe names, account IDs or push tokens.
@MainActor
final class TimerAlerts {
    private let center = UNUserNotificationCenter.current()
    // A permission dialog or pending request lookup can finish after a user
    // pauses one timer, starts another, or leaves this kitchen.
    private var requests = [Int64: UUID]()

    nonisolated static func delay(until end: Int64, now: Date = Date()) -> TimeInterval? {
        let seconds = Double(end) / 1000 - now.timeIntervalSince1970
        guard seconds > 0, seconds <= 86460 else { return nil }
        return seconds
    }

    private func identifier(_ end: Int64) -> String { "rb.timer.\(end)" }

    func cancel() {
        center.removePendingNotificationRequests(withIdentifiers: requests.keys.map { identifier($0) })
        requests.removeAll()
    }

    func handle(_ action: String, end: Int64, in web: WKWebView) {
        let name = identifier(end)
        if action == "timerCancel" {
            requests[end] = nil
            center.removePendingNotificationRequests(withIdentifiers: [name])
            return
        }
        guard Self.delay(until: end) != nil else { return }
        let now = Date()
        requests = requests.filter { Self.delay(until: $0.key, now: now) != nil }
        if action == "timerStatus" {
            let stamp = requests[end] ?? UUID()
            requests[end] = stamp
            Task {
                let pending = await center.pendingNotificationRequests()
                guard stamp == requests[end] else { return }
                if pending.contains(where: { $0.identifier == name }) {
                    await report("set", end: end, in: web)
                }
            }
            return
        }
        guard action == "timerAlert" else { return }
        let stamp = UUID()
        requests[end] = stamp
        Task {
            do {
                let granted = try await center.requestAuthorization(options: [.alert, .sound])
                guard stamp == requests[end], let delay = Self.delay(until: end) else { return }
                guard granted else {
                    requests[end] = nil
                    await report("denied", end: end, in: web)
                    return
                }
                let content = UNMutableNotificationContent()
                content.title = "Kitchen timer"
                content.body = "Time’s up."
                content.sound = .default
                let trigger = UNTimeIntervalNotificationTrigger(timeInterval: delay, repeats: false)
                try await center.add(UNNotificationRequest(identifier: name, content: content, trigger: trigger))
                guard stamp == requests[end] else {
                    if requests[end] == nil { center.removePendingNotificationRequests(withIdentifiers: [name]) }
                    return
                }
                await report("set", end: end, in: web)
            } catch {
                guard stamp == requests[end] else { return }
                requests[end] = nil
                await report("failed", end: end, in: web)
            }
        }
    }

    private func report(_ state: String, end: Int64, in web: WKWebView) async {
        guard Site.accepts(web.url) else { return }
        _ = try? await web.callAsyncJavaScript("window.RBPhone?.timerResult?.(end, state)",
            arguments: ["end": NSNumber(value: end), "state": state], in: nil, contentWorld: .page)
    }
}
