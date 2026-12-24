// Finder launches this helper. The embedded console program can also run directly.
import Foundation

let terminal = Process()
terminal.executableURL = URL(fileURLWithPath: "/usr/bin/open")
let cli = Bundle.main.bundleURL.appendingPathComponent("Contents/MacOS/capacitor-hold-up")
terminal.arguments = ["-b", "com.apple.Terminal", cli.path]
try terminal.run()
terminal.waitUntilExit()
exit(terminal.terminationStatus)
