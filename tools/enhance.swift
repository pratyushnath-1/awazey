// Turns a few simple words into a full prompt with the language model built into macOS. Nothing leaves this Mac.
// Usage: enhance picture|design|delivery, with the words on standard input.
// Build: swiftc -O -parse-as-library tools/enhance.swift -o tools/enhance
import Foundation
import FoundationModels

let guides = [
    "picture": "You write prompts for an image generator. The user gives a few simple words, in English, Hindi or Hinglish. Work out what they want to see and describe that one picture in English, in 25 to 50 words: the subject first, then the place, the light, the view and the style. Keep everything the user asked for, above all how many people or things there are. It is a realistic photograph unless the user names another style. People, homes and streets are Indian unless the user says otherwise. Words in quotation marks are to be written in the picture: copy them exactly, in the same letters and quotation marks. When there are none, do not add any writing. Write only English words outside the quotation marks, so translate Hindi ones. Never name or describe a real person, and do not explain.",
    "design": """
        You describe made-up voices for a voice generator. The user gives a few simple words, in English, Hindi or Hinglish. \
        Work out what they want and describe one speaker in English, in 15 to 35 words: gender, age, accent, pitch, pace, tone and mood. \
        Keep everything the user asked for. \
        Old means over sixty-five, and a grandmother or grandfather is always old. When the words give no age, choose an adult. \
        Name a country or accent only when the user does, otherwise write a neutral accent. Write only English words, so translate Hindi ones. \
        Never name or copy a real person, and do not explain.
        """,
    "delivery": """
        You direct a voice actor. The user gives a few simple words, in English, Hindi or Hinglish, for how a line should sound. \
        Write one direction in English, in 6 to 18 words: the feeling first, then loudness, pace, pitch and breath. \
        Keep everything the user asked for. Say only how to speak, never who speaks: no age, gender, name or accent. \
        Write only English words, so translate Hindi ones. Do not explain.
        """,
]
let examples: [String: [(String, String)]] = [
    "picture": [("naya ghar", "Photograph of a modern two-storey Indian house with white walls, wooden window frames and a small green garden in front, golden evening light, wide view from the street, realistic architecture photography"),
                ("engineer site pe", "Candid photo of one Indian site engineer in a yellow safety vest and white helmet, checking a drawing at a house under construction, concrete columns and steel bars behind, bright daylight, natural colours"),
                ("poster \"GHAR APNA\"", "Clean advertising poster with the large bold headline \"GHAR APNA\" at the top, a warm lit new Indian home at dusk below it, plenty of empty space, simple modern design"),
                ("chai cartoon", "Cheerful flat cartoon drawing of a steaming glass of Indian tea on a wooden table, soft orange and brown colours, thick clean outlines, plain light background")],
    "delivery": [("angry", "Very angry, loud and harsh, biting off every word"),
                 ("dheere se dara hua", "Frightened and hushed, slow, voice trembling, holding the breath"),
                 ("gusse mein", "Furious, loud and sharp, fast, breathing hard through the nose"),
                 ("masti mein", "Playful and teasing, light and bouncy, on the edge of laughing")],
    "design": [("old man", "An elderly man in his seventies with a deep, slightly raspy voice, a neutral accent, slow and thoughtful pace, warm and wise"),
               ("indian girl", "A young Indian woman in her twenties with a bright, clear voice, a light Indian accent, medium-high pitch, lively pace, friendly and cheerful"),
               ("news", "A confident woman in her forties with a clear mid-range voice, neutral accent, steady brisk pace, serious and trustworthy, like a news presenter")],
]

@main struct Enhance {
    static func main() async {
        let kind = CommandLine.arguments.dropFirst().first ?? ""
        let words = String(decoding: FileHandle.standardInput.readDataToEndOfFile(), as: UTF8.self)
        guard let guide = guides[kind], let shown = examples[kind] else { exit(2) }
        let model = SystemLanguageModel(guardrails: .permissiveContentTransformations)
        guard case .available = model.availability else { exit(3) }
        let sample = shown.map { "Words: \($0.0)\nDescription: \($0.1)" }.joined(separator: "\n\n")
        let session = LanguageModelSession(model: model, instructions: guide + "\n\nExamples:\n\n" + sample)
        do {
            let answer = try await session.respond(to: "Words: \(words)\nThe description must clearly match these words: \(words)\nDescription:", options: GenerationOptions(temperature: 0.4))
            print(answer.content)
        } catch {
            FileHandle.standardError.write(Data("\(error)\n".utf8))
            exit(4)
        }
    }
}
