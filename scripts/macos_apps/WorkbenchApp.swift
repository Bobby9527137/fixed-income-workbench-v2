import AppKit
import WebKit

/// Native macOS WKWebView desktop shell for 固收工作台 V2.
/// Build with scripts/make_swift_mac_app.sh (requires Xcode Command Line Tools; no Developer ID).
final class AppDelegate: NSObject, NSApplicationDelegate {
    var window: NSWindow?
    var webView: WKWebView?

    func applicationDidFinishLaunching(_ notification: Notification) {
        runServerHelper()
        buildMenu()
        let base = ProcessInfo.processInfo.environment["FIW2_URL"] ?? "http://127.0.0.1:8790/"
        let frame = NSRect(x: 0, y: 0, width: 1440, height: 920)
        let web = WKWebView(frame: frame, configuration: WKWebViewConfiguration())
        web.autoresizingMask = [.width, .height]
        if let url = URL(string: base) {
            web.load(URLRequest(url: url))
        }
        let win = NSWindow(
            contentRect: frame,
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered,
            defer: false
        )
        win.title = "固收工作台"
        win.minSize = NSSize(width: 1100, height: 700)
        win.contentView = web
        win.center()
        win.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        self.window = win
        self.webView = web
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        return true
    }

    /// Check/start the local Python workbench before loading the page.
    func runServerHelper() {
        guard let script = Bundle.main.path(forResource: "start-workbench", ofType: "sh") else { return }
        let task = Process()
        task.executableURL = URL(fileURLWithPath: "/bin/bash")
        task.arguments = [script]
        task.standardOutput = FileHandle.nullDevice
        task.standardError = FileHandle.nullDevice
        do {
            try task.run()
            task.waitUntilExit()
        } catch {
            // The page will still load and show the browser/network error if the server is down.
        }
    }

    func buildMenu() {
        let mainMenu = NSMenu()
        let appItem = NSMenuItem()
        mainMenu.addItem(appItem)
        let appMenu = NSMenu(title: "固收工作台")
        appMenu.addItem(withTitle: "退出 固收工作台", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appItem.submenu = appMenu

        let editItem = NSMenuItem()
        mainMenu.addItem(editItem)
        let editMenu = NSMenu(title: "编辑")
        editMenu.addItem(withTitle: "撤销", action: Selector(("undo:")), keyEquivalent: "z")
        editMenu.addItem(withTitle: "重做", action: Selector(("redo:")), keyEquivalent: "Z")
        editMenu.addItem(NSMenuItem.separator())
        editMenu.addItem(withTitle: "剪切", action: Selector(("cut:")), keyEquivalent: "x")
        editMenu.addItem(withTitle: "复制", action: Selector(("copy:")), keyEquivalent: "c")
        editMenu.addItem(withTitle: "粘贴", action: Selector(("paste:")), keyEquivalent: "v")
        editMenu.addItem(withTitle: "全选", action: Selector(("selectAll:")), keyEquivalent: "a")
        editItem.submenu = editMenu
        NSApp.mainMenu = mainMenu
    }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
