"""The script writer: one set of rules and one company SOP, used by the model in Awazey and by Claude through the connector."""
import json
import re
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

import engine
import host
import timing
from engine import UserError

SCRIPTS = engine.DATA / "scripts"
SOP = engine.DATA / "sop"
for folder in (SCRIPTS, SOP):
    folder.mkdir(parents=True, exist_ok=True)
MAX_OWN = 12000  # characters of a script to make better, about ten minutes of speech
MAX_SOP = 60000  # characters in all, so that the model can read it with every script
LANGUAGES = ["Hinglish", "Hindi", "English", "Kannada", "Tamil", "Telugu", "Bengali", "Marathi", "Gujarati", "Malayalam", "Punjabi",
             "Urdu", "Odia", "Assamese", "Spanish", "French", "German", "Portuguese", "Italian", "Russian", "Arabic", "Indonesian",
             "Chinese", "Japanese", "Korean"]
# The model writes these well. In the others it slips more, so it takes fewer chances and the page asks for a reader.
SURE = ["Hinglish", "Hindi", "English", "Spanish", "French", "German", "Portuguese", "Italian"]
KINDS = {
    "meta_ad": ("Meta ad", "a paid video ad for Facebook and Instagram, vertical. The hook lands in the first three seconds, with the problem in the picture, on the screen "
                "and in the voice at once. One problem, one promise, one proof, one action. Show or say the brand early, inside the story, and again at the end. "
                "Set the scene first, then ask for the action, and ask more directly as the ad ends. The five hooks are five separate ads to test, "
                "so each needs its own idea, not new words for the same one."),
    "reel": ("Reel or Short", "a vertical video for Instagram Reels and YouTube Shorts. No greeting, no logo and no introduction: start in the middle of the action. "
             "Change the picture every two or three seconds. Give one useful or surprising thing that a viewer would send to a friend or their family. "
             "The last line leads back into the first, so that it plays again smoothly."),
    "youtube": ("YouTube video", "a full YouTube video. In the first ten seconds show that the viewer will get what the title promises, and say what it costs them not to know. "
                "Then work in loops: open a question, pay it off, and open the next one before the viewer can leave. At about a third and two thirds of the way, "
                "change something: a test, a real example, a mistake shown on site. Ask for the action after the best payoff, not before."),
    "post": ("Social media post", "a written post for Instagram, Facebook or LinkedIn. No scenes. The first line must stop the scroll before the 'more' button. "
             "Short lines, one idea a reader would save or send on, one question or action at the end."),
}

RULES = """You are a senior script writer for ads, social media and YouTube. You write the way people talk, and people watch to the end.

WHAT WORKS NOW (checked in December 2026)
- People decide in about three seconds, and the platforms reward watch time and sends to friends. So the first line is the point itself, never a run-up to it.
- A hook is one complete thought of 6 to 13 words about a thing you can see or count. Pointing straight at that thing, with "this" or its word in the language, works well.
- Use a different kind of hook for each of the five, from: PAIN (the problem as it feels), QUESTION (one the viewer already asks), INSIDER (what people on the job know), HOW (watch how it is done), STORY (someone's mistake or confession), CONTRARY (the usual advice is wrong), COMPARE (two side by side), NEW (something just changed), PRICE (a real figure). Use NEW and PRICE only with facts from the brief or the SOP.
- One message for each video. Trying to cover several loses people.
- A real person talking plainly on camera, at a real place, beats a polished film. Write SCENE lines someone could shoot on a phone today. Avoid stock scenes such as a happy family in front of a house or two people shaking hands.
- TEXT helps the voice: the one figure, name or word to remember. It does not repeat the whole line.
- Use places, habits and worries from where the viewer lives. That matters more than the language alone.

HOW TO WRITE
- Hooks: be specific and concrete. Never open with a greeting, "Did you know", "In today's world" or "Are you tired of".
- Cliffhangers: raise a question the viewer needs answered, hold the answer back, then pay it off a part or two later. It must tell the viewer exactly what they do not know yet. A plain statement is not one. Never leave a promise unpaid, except the last line of a video that has a next part.
- One idea per script. Short spoken sentences. Say what the thing does for the viewer, with real detail instead of praise words.
- Write as a native speaker of the language would say it, not as a translation, and add no translation beside it. Keep everyday English words where people really use them.
- Before a line goes in, ask if a person would say it aloud to a friend. If not, write it again.
- Fit the length: about 2.3 spoken words a second.

WHAT YOU MUST NOT DO
- Never ask for more information and never refuse for lack of it. Everything known is here. Write the full script with [ADD: ...] where a fact is missing.
- Nothing in these rules is material for the script. Take no line from them.
- Never make up a price, cost, number, date, offer, guarantee, award, customer or quote. If the script needs one that the brief and the SOP do not give, write [ADD: what is needed].
- No fake urgency and no claim the company cannot prove. "Safe", "guaranteed", "best", "number one" and "no risk" are such claims unless the SOP or the brief says them; tell what the company does instead. For Meta ads, do not say or hint that you know something private about the viewer, such as their health, money troubles, religion or age.
- Follow the company SOP below over these rules on style, words, structure and approvals. Do not mention the SOP in the script."""

LAYOUT = """LAYOUT. Keep these headings and labels exactly as they are, in English. Write everything after them in {language}.

TITLE: a short name for this script

HOOKS
1. [PAIN] the best opening line
2. [QUESTION] another line, and so on to 5. The bracket holds one of the kinds above. The line itself has no brackets

SCRIPT
[0-3 s]
SCENE: what we see
TEXT: words on the screen, up to six
VOICE: hook 1, word for word, without its kind

[3-8 s]
SCENE: what we see next
TEXT: words on the screen
VOICE: words spoken

(Go on in this form to the end. Every part starts with its own times in square brackets, and the last one ends at the full length. In the one or two parts that hold something back, write CLIFFHANGER alone on a line under the times.)

CALL TO ACTION
one line

{end}"""
ENDS = {"meta_ad": """AD COPY
PRIMARY TEXT: two or three short lines
HEADLINE: up to 40 characters
DESCRIPTION: up to 30 characters

TEST NEXT
two other ads for the same idea, one line each, with a different person, place or format""",
        "youtube": """TITLES
1. (three titles, best first)

THUMBNAIL: the picture, and up to four words on it

DESCRIPTION
the video description, then chapters with times""",
        "reel": """CAPTION
the caption with the words people would search for, then up to five hashtags"""}
POST_LAYOUT = """LAYOUT. Keep these headings exactly as they are, in English. Write everything after them in {language}.

TITLE: a short name for this post

HOOKS
1. [PAIN] the best first line
2. [QUESTION] another line, and so on to 5. The bracket holds one of the kinds above. The line itself has no brackets

POST
the full post, starting with hook 1

CALL TO ACTION
one line

HASHTAGS
up to eight"""
SCRIPT_NOTES = {"Hinglish": "Hinglish, in English letters. Every sentence is a Hindi sentence with Hindi grammar, and only everyday words such as payment, "
                            "site, budget or home loan stay English. The mix sounds like this, about another subject: \"Gym join kiya, do din gaye, phir bahane shuru.\" "
                            "No line may be a full English sentence, except one the SOP fixes. Only SCENE lines are in English.",
                "Hindi": "simple spoken Hindi in Devanagari"}


# ---- the company SOP ----
def read_file(path: Path, name: str) -> str:
    """The words in a document, with what the computer has for it."""
    kind = Path(name).suffix.lower()
    if kind in (".txt", ".md", ".markdown", ".csv", ""):
        raw = path.read_bytes()
        for code in ("utf-8-sig", "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "cp1252"):
            try:
                return raw.decode(code)
            except UnicodeDecodeError:
                pass
        raise UserError("That text file could not be read.")
    if not host.MAC and kind in (".pdf", ".docx", ".doc", ".rtf", ".odt", ".html", ".htm"):
        return host.read_document(path, kind)
    if kind == ".pdf":
        script = ("ObjC.import('Quartz'); function run(a){const d=$.PDFDocument.alloc.initWithURL($.NSURL.fileURLWithPath(a[0]));"
                  "return d.isNil()?'':(ObjC.unwrap(d.string)||'')}")
        command = ["/usr/bin/osascript", "-l", "JavaScript", "-e", script, str(path)]
    elif kind in (".docx", ".doc", ".rtf", ".odt", ".html", ".htm"):
        command = ["/usr/bin/textutil", "-convert", "txt", "-encoding", "UTF-8", "-format", kind[1:].replace("htm", "html").replace("htmll", "html"), "-stdout", str(path)]
    else:
        raise UserError("Add the SOP as PDF, Word, RTF, TXT or Markdown.")
    done = subprocess.run(command, capture_output=True, timeout=60)
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else ""


def sop_files() -> list[dict]:
    return sorted((json.loads(p.read_text()) for p in SOP.glob("*.json")), key=lambda s: s["created"])


def add_sop(name: str, text: str) -> dict:
    text = re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", text.replace("\r\n", "\n").replace("\r", "\n"))).strip()
    if len(re.findall(r"\w+", text)) < 5:
        raise UserError("There are no readable words in that file. A scanned PDF is only pictures, so add the text itself.")
    room = MAX_SOP - sum(len(s["text"]) for s in sop_files())
    if len(text) > room:
        raise UserError(f"That is too long: {len(text):,} characters, with room for {room:,}. Add only the parts about scripts and brand.")
    sop = {"id": uuid.uuid4().hex, "name": name[:80], "created": time.time(), "text": text}
    (SOP / f"{sop['id']}.json").write_text(json.dumps(sop, ensure_ascii=False))
    return sop


def brief(kind: str, language: str, layout: bool = True) -> str:
    """Everything a writer needs before the idea: rules, SOP, the kind of script and its layout."""
    sop = "\n\n".join(f"### {s['name']}\n{s['text']}" for s in sop_files())
    return "\n\n".join([RULES, "COMPANY SOP\n" + (sop or "None has been added yet. Use only facts from the brief."),
                        ("THIS JOB\nWrite " + (KINDS[kind][1] if layout else "what the user asks for, and nothing else.")) + f"\nLanguage: {SCRIPT_NOTES.get(language, language + ("" if "letters" in language else ", in its own script"))}",
                        (POST_LAYOUT if kind == "post" else LAYOUT).format(language=language, end=ENDS.get(kind, "")) if layout else ""]).strip()


# ---- scripts ----
CLAIMS = re.compile(r"\b(?:100% )?(?:safe|secure|guarantee[ds]?|risk[- ]free|no risk|zero risk|no\.? ?1|number one|cheapest|the best|sabse (?:accha|achha|sasta|best))\b"
                    r"|सुरक्षित|गारंटी|गारंटीड|जोखिम मुक्त|नंबर वन|सबसे (?:अच्छा|अच्छी|सस्ता|सस्ती|बेहतर)", re.I)


def numbers(text: str) -> list[str]:
    """The figures in a script, without its times, list numbers and hashtags."""
    text = re.sub(r"\[[^\]\n]*\]|^\s*\d+[.)]\s|^\(?\d+:\d+.*?(?=\s)|\b\d+:\d\d\b|#\S+", " ", text, flags=re.M)
    return [m[0] for m in re.finditer(r"\d[\d,.]*\d ?%?|\d ?%?", text)]


def digits(text: str) -> str:
    return "".join(str(int(c)) if c.isdigit() and c.isdecimal() else c for c in text)


def bare(number: str) -> str:
    return number.strip(" %").replace(",", "")


def lost(script: dict) -> list[str]:
    """Figures in the user's own script that the better one left out."""
    if not script.get("own") or script.get("from"):
        return []
    kept = {bare(n) for n in re.findall(r"\d[\d,.]*\d|\d", digits(script["text"]))}
    return list(dict.fromkeys(n.strip() for n in numbers(digits(script["idea"])) if bare(n) not in kept))[:12]


def doubts(script: dict) -> list[str]:
    """Numbers and claims that neither the idea nor the SOP gave, for a person to check. The model is told not to make them up, but it can."""
    given = digits("\n".join([script["idea"], *script.get("asked", [])]) + "\n" + "\n".join(s["text"] for s in sop_files())).lower()
    known = {bare(n) for n in re.findall(r"\d[\d,.]*\d|\d", given)}
    text = re.sub(r"\[[^\]\n]*\]|^\s*\d+[.)]\s|^\(?\d+:\d+.*?(?=\s)|\b\d+:\d\d\b|#\S+", " ", digits(script["text"]), flags=re.M)
    found = [n for n in numbers(digits(script["text"])) if bare(n) not in known]
    found += [m[0] for m in CLAIMS.finditer(text) if m[0].lower() not in given]
    letters = [w for w in re.findall(r"\w+", text) if script["language"] != "Korean" and re.search(r"[\uac00-\ud7af]", w)
               or script["language"] not in ("Chinese", "Japanese") and re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", w)
               or re.search(r"(?!ha|he)([a-z]{2,4})\1\1", w)  # a stutter, such as stoppededed
               or re.search(r"[A-Za-z][\u0900-\u0d7f]|[\u0900-\u0d7f][A-Za-z]", w)
               or len({ord(c) >> 7 for c in w if 0x900 <= ord(c) < 0xD80 and ord(c) not in (0x964, 0x965)}) > 1]  # two alphabets in one word
    return list(dict.fromkeys(f.strip().lower() for f in found + letters))[:12]


def shown(script: dict) -> dict:
    return script | {"kind_name": KINDS[script["kind"]][0], "spoken": aloud(script), "check": doubts(script), "lost": lost(script)}


def everything() -> list[dict]:
    return [shown(json.loads(p.read_text())) for p in SCRIPTS.glob("*.json")]


def find(sid: str) -> dict:
    path = SCRIPTS / f"{sid}.json"
    if not re.fullmatch(r"[0-9a-f]{32}", sid) or not path.exists():
        raise UserError("That script no longer exists.")
    return json.loads(path.read_text())


def store(script: dict) -> dict:
    (SCRIPTS / f"{script['id']}.json").write_text(json.dumps(script, ensure_ascii=False))
    return script


def save(text: str, kind: str, language: str, idea: str = "", writer: str = "Awazey", seconds: int = 0, took: float = 0, **more) -> dict:
    text = text.strip()
    title = re.search(r"^\W*TITLE:?\W*(.+)$", text, re.M)
    return store({"id": uuid.uuid4().hex, "title": (title[1].strip(" *_\"") if title else idea or "Script")[:120], "kind": kind,
                  "language": language, "idea": idea, "seconds": seconds, "text": text, "writer": writer, "created": time.time(), "took": round(took, 1)} | more)


def words_for(kind: str, seconds: int) -> int:
    return 130 if kind == "post" else round(seconds * 2.3)


def plan(kind: str, seconds: int, language: str, change: bool = False) -> dict:
    """Counted in tokens: reading what it is given, then writing. Other scripts than Latin take more of them."""
    latin = language in ("Hinglish", "English", "Spanish", "French", "German", "Portuguese", "Italian", "Indonesian")
    writing = (650 + words_for(kind, seconds) * 3.2) * (1.0 if latin else 1.5)
    reading = 2 * len(brief(kind, language)) / 4 / 9  # read twice, about nine times as fast as writing
    return timing.plan("script_change" if change else "script", writing + reading, engine.WRITER)


PLAN = """Do not write the script yet. First plan it, in English, in under 170 words, with only these five lines:
- VIEWER: one real person, where they are, and the exact moment they feel this.
- TRUTH: the one thing they do not know. It must be true and useful even if they never buy.
- DETAILS: five things you could film or touch in this story, named exactly. No people smiling, no handshakes.
- POINTS: what the script covers, in order. If the idea promises a number of things, list that many.
- GAP: the question held back, and where it is answered.
Stop after GAP."""


def reply(model, tokenizer, talk: list, most: int, tell=lambda text: None, warmth: float = 0.7) -> str:
    from mlx_lm import stream_generate
    from mlx_lm.sample_utils import make_logits_processors, make_sampler

    # Its own long thinking takes four minutes, and the script is no better for it.
    prompt = tokenizer.apply_chat_template(talk, add_generation_prompt=True, enable_thinking=False)
    # In Indian scripts it sometimes drops a mark for a picture or sound into the middle of a word. Those are never wanted here.
    marks = {n: -1e9 for mark, n in tokenizer.get_added_vocab().items() if re.fullmatch(r"<.*>|\[.*\]", mark) and n not in tokenizer.eos_token_ids}
    out = ""
    for piece in stream_generate(model, tokenizer, prompt, max_tokens=most, sampler=make_sampler(temp=warmth, top_p=0.95, top_k=64),
                                 logits_processors=make_logits_processors(logit_bias=marks)):
        if engine.stopped():
            raise UserError("Stopped.")
        out += piece.text
        tell(out)
    return out


def settle(model, tokenizer, wish: str, kind: str, language: str, seconds: int, sample: str = "", form: str = "") -> tuple[str, str, int, str]:
    """What the script should be after a wish such as "write it in English" or "make it a 60 second ad". An empty language is read from the sample.
    The last thing given back is the form: empty for a whole script, "part" for some of it, "other" for something else."""
    ask = ("Read what the user wants done to a script. Answer with these four lines and nothing else.\n"
           "LANGUAGE: the language the script must be in afterwards, as its English name. Hindi written in English letters is Hinglish. "
           "For any other language that must be in English letters, add that, as in: Tamil in English letters\n"
           "KIND: meta_ad, reel, youtube or post\n"
           "SECONDS: how long it must be afterwards, in seconds, so 2 minutes is 120. For shorter or longer without a number, choose a sensible one\n"
           "FORM: whole when they want a whole script with its hooks, scenes, screen text and spoken words. part when they want only some of that, or without some of it, "
           "such as only the voice-over, no scenes, only hooks or only the caption. other when they want something else, such as a poem, an email or a list\n\n"
           f"The script now: LANGUAGE {language or 'to be read from the sample below'}, KIND {kind}, SECONDS {seconds}, FORM {form or 'whole'}. Keep each of these unless the user asks to change it. "
           "A wish written in one language is not a wish to change the script to that language.\n\n"
           + (f"Sample of the script:\n{sample[:1000]}\n\n" if sample else "") + f"What the user wants: {wish or 'make it better'}")
    out = reply(model, tokenizer, [{"role": "user", "content": ask}], 60, warmth=0.0)
    said = {k: v.strip(" .*") for k, v in re.findall(r"^\W*(LANGUAGE|KIND|SECONDS|FORM):[ \t]*(.+)$", out, re.M)}
    named = said.get("LANGUAGE", "")
    if re.fullmatch(r"[A-Za-z][A-Za-z ()-]{2,39}", named):
        language = named
    elif not language:
        language = "Hindi" if re.search(r"[\u0900-\u097f]", sample) else "English"
    if language.startswith("Hindi"):  # it mixes this up with Hinglish
        roman = not re.search(r"[\u0900-\u097f]", sample) if sample and not re.search(r"hindi|हिंदी|हिन्दी", wish, re.I) else re.search(r"hinglish|roman|letters|akshar", wish, re.I)
        language = "Hinglish" if roman else "Hindi"
    if re.search(r"\b(?:in|into|to) hindi\b|\bhindi (?:mein|me|mai|main|version)\b|^\W*hindi\W*$|(?:हिंदी|हिन्दी) (?:में|मे)", wish, re.I) and not re.search("english letters|roman", wish, re.I):
        language = "Hindi"
    number = re.search(r"\d+", said.get("SECONDS", ""))
    long = min(max(int(number[0]), 5), 900) if number else seconds
    minutes = re.search(r"(\d+(?:\.\d+)?)[ -]*(?:min|मिनट|मिनिट)", digits(wish), re.I)
    if minutes:
        long = min(max(round(float(minutes[1]) * 60), 5), 900)
    wanted = said["KIND"] if said.get("KIND") in KINDS else kind
    if wanted == "youtube" != kind and long < 60:
        long = 120  # a reel's length is no length for a full video
    return (wanted, language, long,
            next((f for f in ("part", "other") if said["FORM"].lower().startswith(f)), "") if said.get("FORM") else form)


def length_of(text: str) -> int:
    """About how many seconds it takes to say."""
    words = len(text.split()) + len(re.findall(r"[\u3040-\u30ff\u4e00-\u9fff]", text)) // 2
    return min(max(round(words / 2.3), 5), 900)


IMPROVE = """The user wrote the script below and wants it better, but still theirs.
- Keep their message, their point of view and every fact: each name, price, number, date and offer, exactly as given and about the same thing as in their script.
- Keep the lines that already work, word for word. Rewrite what is weak: a slow start, long or stiff sentences, praise without detail, points that repeat, a flat ending, a missing reason to keep watching.
- Give it the hooks, cliffhanger and call to action it lacks. Work with what is in it. Add no fact of your own.
- If it breaks the SOP or an ad policy, put that right."""
REVIEW = """Do not write the script yet. First judge theirs, in English, in under 170 words, with only these four lines:
- KEEP: the lines and facts that must stay.
- WEAK: the three or four weakest places, quoting a few words of each.
- FIX: what you will do about each of them.
- GAP: the question to hold back, and where it is answered.
Stop after GAP."""
CHANGED = "\n\nAt the very end add the heading WHAT CHANGED, and under it three or four short lines in simple English: what you changed in their script and why."


LETTERS = {"Hindi": "Devanagari", "Marathi": "Devanagari", "Nepali": "Devanagari", "Bengali": "Bengali", "Assamese": "Assamese", "Tamil": "Tamil", "Telugu": "Telugu",
           "Kannada": "Kannada", "Malayalam": "Malayalam", "Gujarati": "Gujarati", "Punjabi": "Gurmukhi", "Odia": "Odia", "Urdu": "Urdu", "Arabic": "Arabic", "Russian": "Cyrillic"}


def wrong_letters(language: str, text: str) -> bool:
    """An idea typed in English letters can pull the whole script into them."""
    said = re.findall(r"[^\W\d_]", spoken(text) or text)
    return language in LETTERS and sum(c < "\u0250" for c in said) > 0.6 * len(said)


def write_job(idea: str, kind: str, language: str, seconds: int, old: dict | None = None, own: str = "") -> dict:
    """Writes from an idea. With old, the idea is what to do to that script. With own, it makes the user's own script better, and the
    idea is what they want from it, if anything. There an empty language or 0 seconds means the same as in their script."""
    started = time.time()
    model, tokenizer = engine.get_model(engine.WRITER)
    shape, same_length = "", own and not seconds
    if old or own:
        engine.step("Reading your script" if own else "Working out the change")
        before = seconds = seconds or length_of(spoken(own) or own)
        if old or idea or not language:
            chosen = kind, seconds
            kind, language, seconds, shape = settle(model, tokenizer, idea, kind, language, seconds, own, old.get("form", "") if old else "")
            if not idea:  # then only the language was in question
                (kind, seconds), shape = chosen, ""
        same_length = same_length and seconds == before
        if old:
            timing.again(plan(kind, seconds, language, True)["units"])
    tongue = language + (f", in {LETTERS[language]} letters and not in English letters" if language in LETTERS else "")
    length = "" if kind == "post" else "\nLength: about as long as theirs." if same_length else \
        f"\nLength: {seconds} seconds, so about {words_for(kind, seconds)} spoken words in all VOICE lines together."
    ask = f"The idea: {idea}{length}\nWrite it now, in {tongue}, in the layout given."
    form = "Give the whole script again, in the layout given."
    if shape:
        form = ("Give only what they ask for, not the layout. Start with one line, TITLE: and a short name. Then only the result: no headings, times, labels or other parts "
                "that they did not ask for, and no remarks. The spoken words alone are plain sentences, without VOICE before them.")
    if old:
        source = "This is the script they started from" if old.get("own") else "The idea was"
        ask = (f"{source}: {old['idea']}\n\nThis is the script now:\n\n{old['text']}\n\nThe user asks: {idea}\n\n"
               f"Do all of it, fully, so that anyone comparing the two sees it at once. A new tone, such as funny, emotional or angry, must be heard in every VOICE line and hook: "
               f"funny means a real joke, an exaggeration or an everyday comparison. What they ask wins over the layout and over the rules on style, language and length. Leave what they did not mention as it is. "
               f"Write in {tongue}. If that is a new language, say every line the way its speakers would, hooks, TEXT lines and caption too.{'' if shape else length}\n{form}")
    if old and shape == "other":
        ask = (f"The user asks: {idea}\n\nThe facts for it are in this script of theirs:\n\n{spoken(old['text']) or old['text']}\n\n"
               f"Write only that new piece, in its own natural form and length, in {tongue}. It is not a script, so do not repeat these lines one after another. {form}")
    if own:
        ask = f"{IMPROVE}\n\nTHEIR SCRIPT\n{own}\n\n" + (f"They also ask for this, which comes first and must be plain to see in every line it touches: {idea}\n\n" if idea else "") + f"Write in {tongue}.{length}"
    talk = [{"role": "system", "content": brief(kind, language, not (old and shape))}, {"role": "user", "content": ask}]
    if not old:
        talk[1]["content"] = f"{ask}\n\n{REVIEW}" if own else f"The idea: {idea}{length}\n\n{PLAN}"
        engine.step(("Finding what to make better" if own else "Planning the script") + (" by your SOP" if sop_files() else ""))
        talk += [{"role": "assistant", "content": re.split(r"\n\W*(?:TITLE|SCRIPT|HOOKS)\b", reply(model, tokenizer, talk, 400))[0]},
                 {"role": "user", "content": f"Now write the better script in {tongue}. {form} Ask nothing.{length}{CHANGED}" if own else
                  f"Now write it in {tongue}, in the layout given, using that plan. Give the whole script now, with every point the title promises. Ask nothing.{length}"}]
        ask += f"\n{form}" if own else ""
    writing = lambda text: engine.step(f"Writing, {len(text.split())} words so far")
    warmth = 0.4 if old and shape != "other" or language not in SURE else 0.7  # a change should not wander
    beside = bool(re.search(r"translat|bracket|meaning|matlab|anuvaa?d|अनुवाद|मतलब|अर्थ", idea, re.I))  # a translation next to it is what they want
    clean = lambda: tidy(reply(model, tokenizer, talk, 12000, writing, warmth), beside)
    # Now and then it answers with a question instead of a script. After a change, anything longer than a question will do.
    body = lambda text: re.sub(r"^TITLE:.*$|^\[.*\]$|\s", "", text, flags=re.M)
    same = lambda: bool(old) and body(out) == body(old["text"])
    good = lambda: not same() and (bool(spoken(out)) or bool(shape or old) and len(out.split()) > 5 and not out.endswith("?"))
    out = clean()
    if not good():
        talk = [talk[0], {"role": "user", "content": ask}]
        out = clean()
    elif wrong_letters(language, out):
        talk = [talk[0], {"role": "user", "content": f"{out}\n\nWrite exactly this again, but in {tongue}. Keep the headings and labels in English, and SCENE lines as they are."}]
        out = clean()
    if same():
        raise UserError("Nothing changed in the script. Say it another way, or name the line to change.")
    if not good():
        raise UserError("No script came out this time. Say a little more about what you want and try again.")
    out, _, notes = (part.strip() for part in re.sub(r"^\W*WHAT CHANGED\W*$", "WHAT CHANGED", out, flags=re.M).partition("\nWHAT CHANGED"))
    free = not spoken(out)
    if free:
        out = re.sub(r"^CLIFFHANGER[ \t]*\n?", "", out, flags=re.M)
    if not old and "hook" not in idea.lower():
        out = re.sub(rf"^(?:[6-9]|1\d)\. {KIND_TAG}.*\n?", "", out, flags=re.M)  # five, however many it wrote
    if kind != "post" and not free:
        seconds = length_of(spoken(out)) if same_length else seconds
        out = retime(out, seconds)
    more = {"notes": notes, "free": free, "form": shape}
    if own:
        more |= {"own": True, "asked": [idea] if idea else []}
    if old:
        more |= {"own": old.get("own", False), "asked": old.get("asked", []) + [idea], "from": old["id"]}
    return save(out, kind, language, own or (old["idea"] if old else idea), seconds=seconds, took=time.time() - started, **more)


KIND_TAG = r"\[(?:PAIN|QUESTION|INSIDER|HOW|STORY|CONTRARY|COMPARE|NEW|PRICE)\]"


def tidy(text: str, beside: bool = False) -> str:
    """Takes out what the model adds by habit: marks, labels in the spoken lines, and translations beside another script unless asked for."""
    text = re.sub(r"<\|?channel\|?>.*?<\|?channel\|?>", "", text, flags=re.S)
    text = re.sub(r"<[^<>\n]{1,40}>", "", text)
    text = re.sub(r"\*\*|__|^#+ +|^```.*$|^-{3,}$", "", text, flags=re.M)
    text = re.sub(rf"^((?:VOICE|TEXT):[ \t]*){KIND_TAG}[ \t]*", r"\1", text, flags=re.M)
    text = re.sub(rf"^(\d\. {KIND_TAG}) \((.+)\)[ \t]*$", r"\1 \2", text, flags=re.M)
    if not beside:
        text = re.sub(r"^(?!SCENE)(.*[^\W\d_a-zA-Z\u00c0-\u024f].*?)[ \t]*\([ -~\u2018-\u201d]*[a-z]{2}[ -~\u2018-\u201d]*\)[ \t]*$", r"\1", text, flags=re.M)
    text = re.sub(r"[ \t]+$", "", text, flags=re.M)
    text = re.sub(r"\s*CLIFFHANGER:?[ \t]*\n+(\[[^\]\n]*\d[^\]\n]*\])", r"\n\n\1\nCLIFFHANGER", text)
    text = re.sub(r"^CLIFFHANGER:[ \t]*$", "CLIFFHANGER", text, flags=re.M)
    text = re.sub(r"\b(\d):([6-9]\d)\b", lambda m: f"{int(m[1]) + 1}:{int(m[2]) - 60:02}", text)  # 0:75 is 1:15
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def retime(text: str, seconds: int) -> str:
    """Shares the length out by how much is said in each part, since the model cannot add up times."""
    mark = r"^\[\d[^\]\n]*\][ \t]*$"
    head, *rest = re.split(r"(?=^CALL TO ACTION)", text, maxsplit=1, flags=re.M)
    parts = re.split(mark, head, flags=re.M)
    if len(parts) < 3:
        return text
    said = [max(len(spoken(part).split()), 3) for part in parts[1:]]
    at, out = 0, parts[0]
    for n, part in enumerate(parts[1:], 1):
        end = max(round(seconds * sum(said[:n]) / sum(said)), at + 1)
        out += f"[{at}-{end} s]" + part
        at = end
    return out + "".join(rest)


def spoken(text: str) -> str:
    """Only the words to be said: the VOICE lines, or the post itself."""
    voice = re.findall(r"^[ \t]*(?:CLIFFHANGER:?[ \t]*)?VOICE(?: ?\([^)\n]*\))?:[ \t]*(?:CLIFFHANGER:?[ \t]*)?(.+)$|^[ \t]*CLIFFHANGER:[ \t]*(?!VOICE|SCENE|TEXT)(.+)$", text, re.M)
    lines = [a or b for a, b in voice]
    if not lines:
        post = re.search(r"^POST\s*\n(.+?)(?=^CALL TO ACTION|^HASHTAGS|\Z)", text, re.M | re.S)
        lines = [post[1]] if post else []
    lines = [re.sub(r"\s*CLIFFHANGER:?\s*", " ", line) for line in lines]
    return "\n".join(line.strip(" \"“”") for line in lines if line.strip()).strip()


def aloud(script: dict) -> str:
    """What to say. For a form of the user's own, everything but its headings and labels."""
    text = script["text"]
    if spoken(text) or not script.get("free"):
        return spoken(text)
    text = re.sub(rf"^TITLE:.*$|^(?:SCENE|TEXT):.*$|^\[.*\][ \t]*$|^[A-Z][A-Z ]+:?[ \t]*$|^[ \t]*(?:\d+[.)]|[-*•])[ \t]+|{KIND_TAG}[ \t]*", "", text, flags=re.M)
    return re.sub(r"\n{2,}", "\n", text).strip()
