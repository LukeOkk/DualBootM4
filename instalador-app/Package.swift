// swift-tools-version: 6.2
import PackageDescription

let package = Package(
    name: "DualBootM4",
    platforms: [.macOS(.v15)],
    products: [
        .executable(name: "DualBootM4", targets: ["DualBootM4"])
    ],
    targets: [
        .executableTarget(
            name: "DualBootM4",
            path: "Sources/DualBootM4"
        ),
        .testTarget(name: "DualBootM4Tests", dependencies: ["DualBootM4"])
    ]
)
