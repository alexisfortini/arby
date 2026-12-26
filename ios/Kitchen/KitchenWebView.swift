import SwiftUI
import UIKit
import WebKit

struct KitchenWebView: UIViewRepresentable {
    @ObservedObject var kitchen: KitchenModel

    func makeCoordinator() -> Coordinator { Coordinator(kitchen) }

    func makeUIView(context: Context) -> WKWebView {
        let config = WKWebViewConfiguration()
        #if DEBUG
        config.applicationNameForUserAgent = "RBKitchen/2.1 RBStoreLab/1 RBTimer/1 RBAgent/1 RBPalette/1 " + Site.nativeToken
        #else
        config.applicationNameForUserAgent = "RBKitchen/2.1 RBTimer/1 RBAgent/1 RBPalette/1 " + Site.nativeToken
        #endif
        config.userContentController.add(context.coordinator, name: "rbPhone")
        let web = WKWebView(frame: .zero, configuration: config)
        web.navigationDelegate = context.coordinator
        web.uiDelegate = context.coordinator
        web.allowsBackForwardNavigationGestures = true
        web.scrollView.contentInsetAdjustmentBehavior = .never
        web.underPageBackgroundColor = UIColor(named: "KitchenBackground")
        web.isOpaque = false
        web.backgroundColor = .clear
        web.scrollView.keyboardDismissMode = .interactive
        kitchen.web = web
        kitchen.agent.web = web
        DispatchQueue.main.async { kitchen.load() }
        return web
    }

    func updateUIView(_ web: WKWebView, context: Context) {}

    static func dismantleUIView(_ web: WKWebView, coordinator: Coordinator) {
        web.configuration.userContentController.removeScriptMessageHandler(forName: "rbPhone")
        web.stopLoading()
    }

    @MainActor
    final class Coordinator: NSObject, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler, WKDownloadDelegate {
        let kitchen: KitchenModel
        private var lastSelection: TimeInterval = 0
        private var destinations = [ObjectIdentifier: URL]()
        init(_ kitchen: KitchenModel) { self.kitchen = kitchen }

        func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
            let origin = message.frameInfo.securityOrigin
            guard message.name == "rbPhone", message.frameInfo.isMainFrame,
                  origin.protocol == "https", origin.host.lowercased() == Site.host,
                  origin.port == 0 || origin.port == 443,
                  let web = message.webView, web === kitchen.web, Site.accepts(web.url),
                  let body = message.body as? [String: Any], let action = body["action"] as? String else { return }
            if action == "palette" {
                guard let preference = body["preference"] as? String,
                      ["dark", "light", "auto"].contains(preference),
                      let theme = body["theme"] as? String, ["dark", "light"].contains(theme) else { return }
                kitchen.appearance = preference == "auto" ? nil : (preference == "dark" ? .dark : .light)
                web.underPageBackgroundColor = UIColor(white: theme == "dark" ? 0 : 250.0 / 255, alpha: 1)
                return
            }
            if action == "ready" {
                kitchen.didLoad(scope: body["scope"] as? String ?? "", guest: body["guest"] as? Bool ?? false)
                return
            }
            if action == "agent" {
                guard kitchen.ready, (body["scope"] as? String) == kitchen.scope else { return }
                kitchen.agent.receive(body)
                return
            }
            guard kitchen.panel == nil else { return }
            switch action {
            case "selection":
                let now = ProcessInfo.processInfo.systemUptime
                guard now - lastSelection > 0.15, !kitchen.scope.isEmpty,
                      (body["scope"] as? String) == kitchen.scope else { return }
                lastSelection = now
                UISelectionFeedbackGenerator().selectionChanged()
            case "timerAlert", "timerStatus", "timerCancel":
                guard !kitchen.scope.isEmpty, (body["scope"] as? String) == kitchen.scope,
                      let end = body["end"] as? NSNumber else { return }
                kitchen.alerts.handle(action, end: end.int64Value, in: web)
            case "offline":
                kitchen.period = ShoppingPeriod.choose(body["period"] as? String,
                    saved: kitchen.checklist?.snapshot.period)
                kitchen.panel = .offline
            case "inbox":
                kitchen.readInbox(offer: false)
                kitchen.panel = .inbox
            case "receipt": kitchen.panel = .receipt
            case "recipe": kitchen.panel = .recipe
            case "share":
                guard let text = body["text"] as? String, !text.isEmpty, text.utf16.count <= 100000 else { return }
                kitchen.sharedText = text
                kitchen.panel = .share
            case "print":
                let printer = UIPrintInteractionController.shared
                printer.printFormatter = web.viewPrintFormatter()
                printer.present(animated: true, completionHandler: nil)
            #if DEBUG
            case "storeLab": kitchen.panel = .storeLab
            #endif
            default: break
            }
        }

        func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                     decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
            guard let url = action.request.url else { decisionHandler(.cancel); return }
            if action.shouldPerformDownload && (Site.accepts(url) ||
                (url.scheme == "blob" && Site.accepts(webView.url) && action.sourceFrame.isMainFrame)) {
                decisionHandler(.download)
            } else if Site.accepts(url) {
                if action.targetFrame == nil {
                    decisionHandler(.cancel)
                    webView.load(action.request)
                } else { decisionHandler(.allow) }
            } else {
                decisionHandler(.cancel)
                if action.navigationType == .linkActivated && action.sourceFrame.isMainFrame
                    && ["https", "http", "mailto"].contains(url.scheme ?? "") {
                    UIApplication.shared.open(url)
                }
            }
        }

        func webView(_ webView: WKWebView, decidePolicyFor response: WKNavigationResponse,
                     decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
            guard Site.accepts(response.response.url) else { decisionHandler(.cancel); return }
            let value = (response.response as? HTTPURLResponse)?.value(forHTTPHeaderField: "Content-Disposition")
            if value?.lowercased().contains("attachment") == true || !response.canShowMIMEType {
                decisionHandler(.download)
            } else { decisionHandler(.allow) }
        }

        func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
            download.delegate = self
        }

        func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) {
            download.delegate = self
        }

        func download(_ download: WKDownload, decideDestinationUsing response: URLResponse,
                      suggestedFilename: String, completionHandler: @escaping (URL?) -> Void) {
            let allowed = ["json", "pdf", "txt", "csv", "ics"]
            let suffix = (suggestedFilename as NSString).pathExtension.lowercased()
            let name = "Arby-" + String(UUID().uuidString.prefix(8)) + "." + (allowed.contains(suffix) ? suffix : "txt")
            let destination = FileManager.default.temporaryDirectory.appendingPathComponent(String(name))
            destinations[ObjectIdentifier(download)] = destination
            completionHandler(destination)
        }

        func downloadDidFinish(_ download: WKDownload) {
            guard let url = destinations.removeValue(forKey: ObjectIdentifier(download)) else { return }
            guard kitchen.panel == nil else { try? FileManager.default.removeItem(at: url); return }
            try? FileManager.default.setAttributes([.protectionKey: FileProtectionType.complete], ofItemAtPath: url.path)
            kitchen.exportURL = url
            kitchen.panel = .export
        }

        func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
            if let destination = destinations.removeValue(forKey: ObjectIdentifier(download)) {
                try? FileManager.default.removeItem(at: destination)
            }
            kitchen.notice = "Couldn’t download the file. Please try again."
        }

        func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
            didFail(error)
        }

        func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
            didFail(error)
        }

        func webView(_ webView: WKWebView, didCommit navigation: WKNavigation!) {
            kitchen.ready = false
            kitchen.agent.reset()
        }

        func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
            // Downloads and static help pages can finish without the phone bridge.
            kitchen.opening = false
        }

        private func didFail(_ error: Error) {
            let issue = error as NSError
            if issue.domain == NSURLErrorDomain && issue.code == NSURLErrorCancelled { return }
            // Following a download stops navigation without losing the open kitchen.
            if ["WebKitErrorDomain", "WKErrorDomain"].contains(issue.domain) && issue.code == 102 { return }
            kitchen.offline = true
        }

        func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
            kitchen.reopen()
        }

        private func presenter(_ web: WKWebView) -> UIViewController? {
            var controller = web.window?.rootViewController
            while let next = controller?.presentedViewController { controller = next }
            return controller
        }

        func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                     initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
            guard frame.isMainFrame, Site.accepts(webView.url), let controller = presenter(webView) else {
                completionHandler(false)
                return
            }
            let alert = UIAlertController(title: "Arby", message: message, preferredStyle: .alert)
            alert.addAction(UIAlertAction(title: "Cancel", style: .cancel) { _ in completionHandler(false) })
            alert.addAction(UIAlertAction(title: "Continue", style: .default) { _ in completionHandler(true) })
            controller.present(alert, animated: true)
        }

        func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String,
                     initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
            guard frame.isMainFrame, Site.accepts(webView.url), let controller = presenter(webView) else {
                completionHandler()
                return
            }
            let alert = UIAlertController(title: "Arby", message: message, preferredStyle: .alert)
            alert.addAction(UIAlertAction(title: "OK", style: .default) { _ in completionHandler() })
            controller.present(alert, animated: true)
        }

        func webView(_ webView: WKWebView, runJavaScriptTextInputPanelWithPrompt prompt: String,
                     defaultText: String?, initiatedByFrame frame: WKFrameInfo,
                     completionHandler: @escaping (String?) -> Void) {
            guard frame.isMainFrame, Site.accepts(webView.url), let controller = presenter(webView) else {
                completionHandler(nil)
                return
            }
            let alert = UIAlertController(title: "Arby", message: prompt, preferredStyle: .alert)
            alert.addTextField { field in field.text = defaultText }
            alert.addAction(UIAlertAction(title: "Cancel", style: .cancel) { _ in completionHandler(nil) })
            alert.addAction(UIAlertAction(title: "Save", style: .default) { [weak alert] _ in
                completionHandler(alert?.textFields?.first?.text)
            })
            controller.present(alert, animated: true)
        }
    }
}
