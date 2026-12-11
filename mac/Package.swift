// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "Inky",
    platforms: [.macOS(.v14)],
    products: [
        .executable(name: "Inky", targets: ["Inky"]),
    ],
    targets: [
        // Pure logic, no AppKit: title rules (parity with watcher/laptop.py), debounce,
        // enforcement matching, overlay placement, WAV, tiny HTTP. Unit-tested.
        .target(name: "InkyCore"),
        // The menu-bar app: AppKit, Accessibility, WebKit, AVFoundation, Carbon hotkey.
        .executableTarget(name: "Inky", dependencies: ["InkyCore"]),
        .testTarget(name: "InkyCoreTests", dependencies: ["InkyCore"]),
    ]
)
