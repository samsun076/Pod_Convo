// swift-tools-version: 6.2
// The speaker-label helper (spec §3, §6.3): audio file in, who spoke when out, as JSON.
// Built by CI (.github/workflows/speaker-helper.yml); the app downloads it (src/pod_convo/speakers.py).
import PackageDescription

let package = Package(
    name: "pod-convo-speakers",
    platforms: [.macOS(.v15)],  // FluidAudio's offline pipeline crashes on macOS 14 (Apple BNNS bug)
    dependencies: [
        // Only the diarization part: no text-to-speech, so the helper is one file with no resource bundles.
        .package(url: "https://github.com/FluidInference/FluidAudio", exact: "0.18.6", traits: ["Diarizer"]),
    ],
    targets: [
        .executableTarget(
            name: "pod-convo-speakers",
            dependencies: [.product(name: "FluidAudio", package: "FluidAudio")]
        ),
    ]
)
