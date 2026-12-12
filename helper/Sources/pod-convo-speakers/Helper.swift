// pod-convo-speakers <audio> [--model nemotron|community-1] [--models-dir <dir>] [--out <file>]
//
// Reads an audio file (WAV, M4A, MP3…: whatever macOS can open) and writes who spoke when, as JSON,
// to --out (or stdout):
//   {"model": "nemotron-3-offline", "speakers": ["S1", "S2"],
//    "turns": [{"start": 0.0, "end": 4.2, "speaker": "S1"}, …]}
// plus "fallback_reason" when community-1 was used because Nemotron 3 failed. Turns are exclusive: one Speaker at a time, never overlapping. Times are seconds.
// Speakers are named S1, S2… in the order they first speak.
//
// Models are downloaded by FluidAudio on first run into --models-dir. No account or token.
// If Nemotron 3 can't be downloaded or run, community-1 is used instead, by itself.
// Exit code 0 = JSON written; 1 = failed (the reason is on stderr); 2 = bad arguments.
import FluidAudio
import Foundation

struct Turn: Encodable {
    let start: Double
    let end: Double
    let speaker: String
}

struct Labels: Encodable {
    let model: String
    let fallback_reason: String?
    let speakers: [String]
    let turns: [Turn]
}

enum Model: String {
    case nemotron
    case community1 = "community-1"
}

let maxSpeakers = 8  // spec §6.3; also all Nemotron 3 can tell apart
let minTurnSeconds = 0.2  // shorter blips are dropped, as FluidAudio does by default

@main
struct Helper {
    static func main() async {
        var args = Array(CommandLine.arguments.dropFirst())
        func option(_ name: String) -> String? {
            guard let i = args.firstIndex(of: name), i + 1 < args.count else { return nil }
            let value = args[i + 1]
            args.removeSubrange(i...(i + 1))
            return value
        }
        let modelName = option("--model") ?? Model.nemotron.rawValue
        let modelsDir = option("--models-dir").map { URL(fileURLWithPath: $0, isDirectory: true) }
        let out = option("--out")
        guard args.count == 1, let model = Model(rawValue: modelName) else {
            fail(
                "Usage: pod-convo-speakers <audio> [--model nemotron|community-1] [--models-dir <dir>] [--out <file>]",
                code: 2)
        }
        do {
            let audio = try AudioConverter().resampleAudioFile(path: args[0])  // 16 kHz mono
            let labels = try await label(audio, model: model, modelsDir: modelsDir)
            let encoder = JSONEncoder()
            encoder.outputFormatting = [.sortedKeys]
            let json = try encoder.encode(labels)
            if let out {
                try json.write(to: URL(fileURLWithPath: out), options: .atomic)
            } else {
                FileHandle.standardOutput.write(json + Data("\n".utf8))
            }
        } catch {
            fail("\(error)", code: 1)
        }
    }

    static func label(_ audio: [Float], model: Model, modelsDir: URL?) async throws -> Labels {
        if model == .nemotron {
            do {
                // Debug only: "1" makes Nemotron fail, so the community-1 fallback runs.
                if ProcessInfo.processInfo.environment["POD_CONVO_FAIL_NEMOTRON"] == "1" {
                    throw HelperError("Forced to fail by POD_CONVO_FAIL_NEMOTRON=1 (debug switch).")
                }
                return try await nemotron(audio, modelsDir: modelsDir)
            } catch {
                log("Nemotron 3 failed, using community-1: \(error)")
                return try await community1(audio, modelsDir: modelsDir, fallbackReason: "\(error)")
            }
        }
        return try await community1(audio, modelsDir: modelsDir, fallbackReason: nil)
    }

    /// NVIDIA Nemotron 3 Diarization, `offline` preset (spec §6.3).
    static func nemotron(_ audio: [Float], modelsDir: URL?) async throws -> Labels {
        let config = Nemotron3Config.offline
        let models = try await Nemotron3Models.loadFromHuggingFace(config: config, cacheDirectory: modelsDir)
        let diarizer = Nemotron3Diarizer(config: config, models: models)
        let (probabilities, frames) = try diarizer.processComplete(audio)
        // Exclusive: in each 10 ms frame, the most likely Speaker above the threshold, or no one.
        let n = maxSpeakers
        var frameSpeaker = [Int?](repeating: nil, count: frames)
        for frame in 0..<frames {
            var best: (speaker: Int, p: Float)? = nil
            for speaker in 0..<n {
                let p = probabilities[frame * n + speaker]
                if p > 0.5, p > (best?.p ?? 0) { best = (speaker, p) }
            }
            frameSpeaker[frame] = best?.speaker
        }
        var runs: [(start: Double, end: Double, speaker: String)] = []
        var frame = 0
        while frame < frames {
            guard let speaker = frameSpeaker[frame] else {
                frame += 1
                continue
            }
            let start = frame
            while frame < frames, frameSpeaker[frame] == speaker { frame += 1 }
            runs.append((Double(start) * 0.01, Double(frame) * 0.01, "\(speaker)"))
        }
        return labels(model: "nemotron-3-offline", fallbackReason: nil, runs: runs)
    }

    /// pyannote community-1 through FluidAudio's offline Core ML pipeline, exclusive output.
    static func community1(_ audio: [Float], modelsDir: URL?, fallbackReason: String?) async throws -> Labels {
        let config = OfflineDiarizerConfig(exclusiveSegments: true).withSpeakers(max: maxSpeakers)
        let manager = OfflineDiarizerManager(config: config)
        try await manager.prepareModels(directory: modelsDir)
        let result = try await manager.process(audio: audio)
        let runs = result.segments
            .sorted { $0.startTimeSeconds < $1.startTimeSeconds }
            .map { (start: Double($0.startTimeSeconds), end: Double($0.endTimeSeconds), speaker: $0.speakerId) }
        return labels(model: "community-1", fallbackReason: fallbackReason, runs: runs)
    }

    /// Drops blips, renames Speakers S1, S2… by first appearance, and rounds times to 10 ms.
    static func labels(
        model: String, fallbackReason: String?, runs: [(start: Double, end: Double, speaker: String)]
    ) -> Labels {
        var names: [String: String] = [:]
        var speakers: [String] = []
        var turns: [Turn] = []
        for run in runs where run.end - run.start >= minTurnSeconds {
            let name: String
            if let known = names[run.speaker] {
                name = known
            } else {
                name = "S\(speakers.count + 1)"
                names[run.speaker] = name
                speakers.append(name)
            }
            turns.append(Turn(start: round2(run.start), end: round2(run.end), speaker: name))
        }
        return Labels(model: model, fallback_reason: fallbackReason, speakers: speakers, turns: turns)
    }

    static func round2(_ x: Double) -> Double { (x * 100).rounded() / 100 }
}

struct HelperError: Error, CustomStringConvertible {
    let description: String
    init(_ description: String) { self.description = description }
}

func log(_ message: String) {
    FileHandle.standardError.write(Data((message + "\n").utf8))
}

func fail(_ message: String, code: Int32) -> Never {
    log(message)
    exit(code)
}
