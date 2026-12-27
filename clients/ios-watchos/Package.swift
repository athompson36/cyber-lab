// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "CyberLabKit",
    platforms: [
        .iOS(.v17),
        .watchOS(.v10),
        .macOS(.v14),
    ],
    products: [
        .library(name: "CyberLabKit", targets: ["CyberLabKit"]),
    ],
    targets: [
        .target(name: "CyberLabKit"),
    ]
)
