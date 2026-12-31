// Awazey or Nazarey in a window of its own on a Mac. It starts the app, shows it, and stops it when the window is closed.
// tools/icon.sh puts it into Awazey.app and Nazarey.app, and writes beside it which one it is and the folder of this copy. After a change here, build it again:
// xcrun swiftc -O -target arm64-apple-macos13.0 tools/window.swift -o icon/awazey-mac && strip -x icon/awazey-mac && codesign -f -s - icon/awazey-mac
import AVFoundation
import Cocoa
import WebKit

final class App: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate {
    let folder = URL(fileURLWithPath: Bundle.main.object(forInfoDictionaryKey: "AwazeyFolder") as? String ?? "/")
    let name = Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as? String ?? "Awazey", part = Bundle.main.object(forInfoDictionaryKey: "AwazeyPart") as? String ?? "voice"
    let server = Process(), holds = Pipe(), says = Pipe()
    var window: NSWindow!, page: WKWebView!, sign: NSStackView!
    var home: URL?, leaving = false

    func applicationDidFinishLaunching(_: Notification) {
        menus()
        let look = WKWebViewConfiguration()
        look.preferences.isElementFullscreenEnabled = true
        look.mediaTypesRequiringUserActionForPlayback = []
        page = WKWebView(frame: .zero, configuration: look)
        page.navigationDelegate = self
        page.uiDelegate = self
        page.allowsMagnification = false
        page.underPageBackgroundColor = ground
        page.isHidden = true

        let screen = NSScreen.main?.visibleFrame.size ?? NSSize(width: 1320, height: 880)
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: min(1320, screen.width - 40), height: min(880, screen.height - 40)),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.title = name
        window.titlebarAppearsTransparent = true
        window.backgroundColor = ground
        window.minSize = NSSize(width: 380, height: 520)
        window.isReleasedWhenClosed = false
        window.delegate = self
        window.center()
        window.setFrameAutosaveName(name)

        let picture = NSImageView(image: NSApp.applicationIconImage)
        let words = NSTextField(labelWithString: "Opening " + name)
        words.textColor = .secondaryLabelColor
        words.font = .systemFont(ofSize: 15)
        sign = NSStackView(views: [picture, words])
        sign.orientation = .vertical
        sign.spacing = 14
        let all = NSView()
        for v in [page!, sign!] as [NSView] {
            v.translatesAutoresizingMaskIntoConstraints = false
            all.addSubview(v)
        }
        NSLayoutConstraint.activate([
            picture.widthAnchor.constraint(equalToConstant: 96), picture.heightAnchor.constraint(equalToConstant: 96),
            sign.centerXAnchor.constraint(equalTo: all.centerXAnchor), sign.centerYAnchor.constraint(equalTo: all.centerYAnchor),
            page.leadingAnchor.constraint(equalTo: all.leadingAnchor), page.trailingAnchor.constraint(equalTo: all.trailingAnchor),
            page.topAnchor.constraint(equalTo: all.topAnchor), page.bottomAnchor.constraint(equalTo: all.bottomAnchor),
        ])
        window.contentView = all
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        start()
    }

    let ground = NSColor(name: nil) { $0.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua ? NSColor(red: 0.055, green: 0.06, blue: 0.075, alpha: 1) : NSColor(white: 0.96, alpha: 1) }

    // ---- the app itself ----
    func start() {
        server.executableURL = folder.appendingPathComponent(".venv/bin/python")
        server.arguments = [folder.appendingPathComponent("window.py").path, "serve", part]
        server.currentDirectoryURL = folder
        server.standardInput = holds // closes when this app ends in any way, and the server then stops
        server.standardOutput = says
        server.terminationHandler = { _ in DispatchQueue.main.async { self.stopped() } }
        says.fileHandleForReading.readabilityHandler = { pipe in
            let line = String(decoding: pipe.availableData, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
            if line.hasPrefix("http"), let url = URL(string: line) {
                pipe.readabilityHandler = nil
                DispatchQueue.main.async { self.home = url; self.page.load(URLRequest(url: url)) }
            }
        }
        do { try server.run() } catch { stopped() }
    }

    func stopped() {
        if leaving { return }
        leaving = true
        let note = NSAlert()
        note.messageText = home == nil ? "\(name) did not start" : "\(name) stopped"
        note.informativeText = home == nil
            ? "It looks for its files in \(folder.path). If you moved that folder, or macOS asked and you chose Don't Allow, run the installer again and choose Allow."
            : "Open it again. Everything you had finished is saved."
        note.runModal()
        NSApp.terminate(nil)
    }

    func windowShouldClose(_: NSWindow) -> Bool {
        NSApp.terminate(nil)
        return false
    }

    /// Closing in the middle of a job would throw the work away, so that asks first.
    func applicationShouldTerminate(_: NSApplication) -> NSApplication.TerminateReply {
        guard !leaving, let home, let status = URL(string: "/api/status", relativeTo: home) else { return .terminateNow }
        var ask = URLRequest(url: status)
        ask.timeoutInterval = 2
        URLSession.shared.dataTask(with: ask) { data, _, _ in
            let said = data.flatMap { try? JSONSerialization.jsonObject(with: $0) } as? [String: Any]
            DispatchQueue.main.async {
                var go = true
                if said?["busy"] as? Bool == true {
                    let note = NSAlert()
                    note.messageText = "\(self.name) is still working"
                    note.informativeText = "If you close it now, the job is stopped and has to be started again."
                    note.addButton(withTitle: "Keep Working")
                    note.addButton(withTitle: "Close Anyway")
                    go = note.runModal() == .alertSecondButtonReturn
                }
                self.leaving = go
                NSApp.reply(toApplicationShouldTerminate: go)
            }
        }.resume()
        return .terminateLater
    }

    func applicationWillTerminate(_: Notification) {
        try? holds.fileHandleForWriting.close()
    }

    func applicationShouldHandleReopen(_: NSApplication, hasVisibleWindows _: Bool) -> Bool {
        window.makeKeyAndOrderFront(nil)
        return true
    }

    // ---- what a page expects from its browser ----
    func webView(_: WKWebView, didFinish _: WKNavigation!) {
        page.isHidden = false
        sign.isHidden = true
        window.makeFirstResponder(page)
    }

    func webView(_ view: WKWebView, didFailProvisionalNavigation _: WKNavigation!, withError problem: Error) {
        if (problem as NSError).code == NSURLErrorCannotConnectToHost, let home { DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { view.load(URLRequest(url: home)) } }
    }

    func webViewWebContentProcessDidTerminate(_ view: WKWebView) { view.reload() }

    func webView(_: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if action.shouldPerformDownload { return decisionHandler(.download) }
        guard let url = action.request.url, let host = url.host, host != home?.host else { return decisionHandler(.allow) }
        if action.targetFrame?.isMainFrame != false { NSWorkspace.shared.open(url) } // other sites belong in the browser
        decisionHandler(.cancel)
    }

    func webView(_: WKWebView, decidePolicyFor answer: WKNavigationResponse, decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        let kind = (answer.response as? HTTPURLResponse)?.value(forHTTPHeaderField: "Content-Disposition") ?? ""
        decisionHandler(kind.hasPrefix("attachment") || !answer.canShowMIMEType ? .download : .allow)
    }

    func webView(_: WKWebView, navigationAction _: WKNavigationAction, didBecome download: WKDownload) { download.delegate = self }
    func webView(_: WKWebView, navigationResponse _: WKNavigationResponse, didBecome download: WKDownload) { download.delegate = self }

    func download(_: WKDownload, decideDestinationUsing _: URLResponse, suggestedFilename name: String, completionHandler: @escaping (URL?) -> Void) {
        let panel = NSSavePanel()
        panel.nameFieldStringValue = name
        panel.directoryURL = FileManager.default.urls(for: .downloadsDirectory, in: .userDomainMask).first
        panel.beginSheetModal(for: window) { answer in
            guard answer == .OK, let url = panel.url else { return completionHandler(nil) }
            try? FileManager.default.removeItem(at: url) // the panel has already asked about replacing it
            completionHandler(url)
        }
    }

    func download(_: WKDownload, didFailWithError problem: Error, resumeData _: Data?) {
        if (problem as NSError).code == NSURLErrorCancelled { return }
        let note = NSAlert()
        note.messageText = "The file could not be saved"
        note.informativeText = problem.localizedDescription
        note.beginSheetModal(for: window)
    }

    func webView(_: WKWebView, createWebViewWith _: WKWebViewConfiguration, for action: WKNavigationAction, windowFeatures _: WKWindowFeatures) -> WKWebView? {
        if let url = action.request.url { NSWorkspace.shared.open(url) }
        return nil
    }

    func webView(_: WKWebView, runOpenPanelWith wanted: WKOpenPanelParameters, initiatedByFrame _: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = wanted.allowsMultipleSelection
        panel.canChooseDirectories = wanted.allowsDirectories
        panel.beginSheetModal(for: window) { completionHandler($0 == .OK ? panel.urls : nil) }
    }

    func webView(_: WKWebView, runJavaScriptAlertPanelWithMessage text: String, initiatedByFrame _: WKFrameInfo, completionHandler: @escaping () -> Void) {
        let note = NSAlert()
        note.messageText = text
        note.beginSheetModal(for: window) { _ in completionHandler() }
    }

    func webView(_: WKWebView, runJavaScriptConfirmPanelWithMessage text: String, initiatedByFrame _: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        let note = NSAlert()
        note.messageText = text
        note.addButton(withTitle: "OK")
        note.addButton(withTitle: "Cancel")
        note.beginSheetModal(for: window) { completionHandler($0 == .alertFirstButtonReturn) }
    }

    func webView(_: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame _: WKFrameInfo, type: WKMediaCaptureType, decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        decisionHandler(origin.host == home?.host && type == .microphone ? .grant : .deny) // macOS still asks the person once
    }

    // ---- menus: without them Command-C, Command-V and Command-Q do nothing ----
    func menus() {
        let bar = NSMenu()
        func add(_ title: String, _ items: [(String, Selector?, String, NSEvent.ModifierFlags)]) {
            let menu = NSMenu(title: title)
            for (name, act, key, with) in items {
                if name.isEmpty { menu.addItem(.separator()); continue }
                let item = menu.addItem(withTitle: name, action: act, keyEquivalent: key)
                item.keyEquivalentModifierMask = with
            }
            let top = NSMenuItem()
            top.submenu = menu
            bar.addItem(top)
        }
        add(name, [("About " + name, #selector(NSApplication.orderFrontStandardAboutPanel(_:)), "", []), ("", nil, "", []),
                       ("Hide " + name, #selector(NSApplication.hide(_:)), "h", .command), ("Hide Others", #selector(NSApplication.hideOtherApplications(_:)), "h", [.command, .option]), ("", nil, "", []),
                       ("Quit " + name, #selector(NSApplication.terminate(_:)), "q", .command)])
        add("Edit", [("Undo", Selector(("undo:")), "z", .command), ("Redo", Selector(("redo:")), "z", [.command, .shift]), ("", nil, "", []),
                     ("Cut", #selector(NSText.cut(_:)), "x", .command), ("Copy", #selector(NSText.copy(_:)), "c", .command),
                     ("Paste", #selector(NSText.paste(_:)), "v", .command), ("Select All", #selector(NSText.selectAll(_:)), "a", .command)])
        add("View", [("Reload", #selector(WKWebView.reload(_:)), "r", .command), ("Enter Full Screen", #selector(NSWindow.toggleFullScreen(_:)), "f", [.command, .control])])
        add("Window", [("Minimize", #selector(NSWindow.performMiniaturize(_:)), "m", .command), ("Zoom", #selector(NSWindow.performZoom(_:)), "", []), ("Close", #selector(NSWindow.performClose(_:)), "w", .command)])
        NSApp.mainMenu = bar
    }
}

let app = NSApplication.shared, awazey = App()
app.setActivationPolicy(.regular)
app.delegate = awazey
app.run()
