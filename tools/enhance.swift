// Turns a few simple words into a full prompt with the language model built into macOS. Nothing leaves this Mac.
// Usage: enhance picture|sound|music|design|delivery, with the words on standard input.
// Build: swiftc -O -parse-as-library tools/enhance.swift -o tools/enhance
import Foundation
import FoundationModels

let guides = [
    "picture": "You write prompts for an image generator. The user gives a few simple words, in English, Hindi or Hinglish. Work out what they want to see and describe that one picture in English, in 25 to 50 words: the subject first, then the place, the light, the view and the style. Keep everything the user asked for, above all how many people or things there are. It is a realistic photograph unless the user names another style. People, homes and streets are Indian unless the user says otherwise. Words in quotation marks are to be written in the picture: copy them exactly, in the same letters and quotation marks. When there are none, do not add any writing. Write only English words outside the quotation marks, so translate Hindi ones. Never name or describe a real person, and do not explain.",
    "sound": """
        You write prompts for a sound effect generator. The user gives a few simple words, in English, Hindi or Hinglish. \
        Work out what they want to hear and describe that one sound in English, in 10 to 25 words: what makes the sound, \
        the material or place, how near it is, and how it changes. Keep everything the user asked for. \
        Describe only what can be heard, never light, colour, screens or pictures. \
        Video editing words such as whoosh, swipe, riser, impact or transition mean short, clean sound design. \
        Pick the most typical sound: a dog barks, a car engine runs, a crowd cheers. \
        Write only English words, so translate Hindi ones. Do not add speech or music, and do not explain.
        """,
    "music": """
        You write prompts for a music generator that cannot sing. The user gives a few simple words, in English, Hindi or Hinglish. \
        Work out what they want and describe one instrumental track in English, in 12 to 30 words: genre, two to four instruments, \
        mood, how it builds, and a tempo in BPM. Keep everything the user asked for. \
        Music for an ad, a brand, a reel or a company is bright, modern and positive unless the user says otherwise. \
        Write only English words, so translate Hindi ones. Do not mention vocals, and do not explain.
        """,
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
    "sound": [("rain", "Steady heavy rain falling on a tin roof, close and detailed, with water dripping from the edge and faint distant thunder"),
              ("glitch", "Short digital glitch sound with rapid stutters, distorted static bursts and a sharp electronic zap, close and crisp, ending in a clean cut"),
              ("riser", "Rising synth tone with swelling white noise, building steadily in pitch and loudness, tense and wide, stopping suddenly at the peak"),
              ("whoosh", "Fast smooth whoosh of rushing air passing from left to right, deep at first then thin, close and clean, with a short soft tail"),
              ("notification", "Two short soft bell chimes rising in pitch, bright and friendly, close and clean, with a gentle ring fading out"),
              ("swipe", "Quick light swish like paper sliding across a table, short and airy, close and clean"),
              ("impact", "Deep heavy boom with a hard punchy hit at the start, wide and powerful, low rumble fading slowly in a huge hall"),
              ("pop", "Single soft bubble pop, short and round with a light snap, close and dry, no echo"),
              ("tez baarish", "Hard monsoon rain hammering on a concrete roof, wide and loud, with water gushing from a pipe and wind gusts"),
              ("darwaza", "An old wooden door creaking open slowly on rusty hinges, close up, in a quiet empty room")],
    "music": [("happy", "Bright upbeat pop instrumental with acoustic guitar, claps, bass and light drums, cheerful and sunny, building to a full chorus, 118 BPM"),
              ("company video ke liye", "Clean modern corporate instrumental with muted guitar, piano and soft drums, optimistic and confident, building gently, 110 BPM"),
              ("shaadi", "Festive Indian wedding instrumental with dhol, shehnai and tabla, joyful and energetic, building steadily, 125 BPM")],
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
        // Left in, the glitch example leaks into beeps, barks and typing.
        let sample = shown.filter { $0.0 != "glitch" || words.lowercased().contains("glitch") }.map { "Words: \($0.0)\nDescription: \($0.1)" }.joined(separator: "\n\n")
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
