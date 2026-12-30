"""Writes Hindi typed in English letters in its own script, word by word, so no word is ever changed for another.
Maya reads Devanagari far more reliably, above all when acting. English words stay as they are."""
import re
import unicodedata

WORDS = """
मैं main mai|में mein me|हूँ hoon hun hu|है hai he|हैं hain|हो ho|था tha|थी thi|थे the|नहीं nahi nahin nai nhi|मत mat|ना na naa|और aur or|या ya|
का ka|की ki|के ke|को ko|से se|पर par pe|तक tak|ने ne|तो to toh|भी bhi|ही hi|जी ji|हाँ haan han|ये ye|यह yeh yah|वो wo woh vo|वह vah|इस is iss|उस us uss|
इन in|उन un|इसे ise isse|उसे use usse|इसका iska|इसकी iski|इसके iske|उसका uska|उसकी uski|उसके uske|इनका inka|उनका unka|उनकी unki|उनके unke|उन्हें unhe unhen|इन्हें inhe inhen|
हम hum ham|हमें hume humein hamein|हमारा hamara humara|हमारी hamari humari|हमारे hamare humare|मुझे mujhe muje|मुझ mujh|मेरा mera|मेरी meri|मेरे mere|
तू tu|तुम tum|तुम्हें tumhe tumhein|तुम्हारा tumhara|तुम्हारी tumhari|तुम्हारे tumhare|तुझे tujhe|तेरा tera|तेरी teri|तेरे tere|आप aap|आपका aapka apka|आपकी aapki apki|आपके aapke apke|आपको aapko apko|
अपना apna|अपनी apni|अपने apne|क्या kya|क्यों kyun kyon kyu|कैसे kaise|कैसा kaisa|कैसी kaisi|कौन kaun|कब kab|कहाँ kahan kaha|कहीं kahin|यहाँ yahan yaha|यहीं yahin|वहाँ wahan waha|वहीं wahin|
कितना kitna|कितनी kitni|कितने kitne|जब jab|तब tab|अब ab|अभी abhi|कभी kabhi|फिर phir fir|जहाँ jahan|जो jo|जिस jis|जैसे jaise|जैसा jaisa|जैसी jaisi|ऐसा aisa|ऐसी aisi|ऐसे aise|वैसे waise|
कोई koi|कुछ kuch kuchh|किसी kisi|किसने kisne|किस kis|सब sab|सभी sabhi|सबसे sabse|बहुत bahut bohot bahot|थोड़ा thoda|थोड़ी thodi|थोड़े thode|ज़्यादा zyada jyada|कम kam|बस bas|सिर्फ़ sirf|लेकिन lekin|मगर magar|क्योंकि kyunki kyonki|
अगर agar|वरना warna varna|शायद shayad|बिना bina|साथ saath sath|बाद baad|पहले pehle pahle|पहली pehli|पहला pehla|आगे aage|पीछे peeche piche|ऊपर upar|नीचे neeche niche|अंदर andar|अन्दर andr|बाहर bahar baahar|पास paas|दूर door dur|सामने samne saamne|
एक ek|दो do|तीन teen|चार char chaar|पाँच paanch panch|छह chhe|सात saat|आठ aath|नौ nau|दस dus das|सौ sau|हज़ार hazaar hazar|लाख lakh|करोड़ crore karod|
आज aaj|कल kal|रात raat|दिन din|सुबह subah|शाम shaam sham|साल saal|महीने mahine|हफ़्ते hafte|वक़्त waqt vaqt|समय samay|
कर kar|करो karo|करना karna|करने karne|करके karke|करता karta|करती karti|करते karte|करेंगे karenge|करूँगा karunga|करूँ karu karun|करें karein karen|किया kiya|की kee|किए kiye|कीजिए kijiye|गया gaya|गई gayi gai|गए gaye|
जा ja jaa|जाओ jao jaao|जाना jana jaana|जाने jaane jane|जाता jata jaata|जाती jati jaati|जाते jate jaate|जाएगा jayega jaega|जाएगी jayegi|जाएँगे jayenge|आ aa|आओ aao|आना aana|आने aane|आया aaya aya|आई aayi aai|आए aaye|आता aata|आती aati|आते aate|आएगा aayega aaega|आएगी aayegi|
दे de|देना dena|देने dene|देता deta|देते dete|दिया diya|दी di|दिए diye|देखो dekho|देख dekh|देखा dekha|देखी dekhi|देखना dekhna|देखते dekhte|देखिए dekhiye|ले le|लो lo|लेना lena|लेने lene|लेता leta|लिया liya|ली li|लिए liye|
रह reh rah|रहा raha|रही rahi|रहे rahe|रहो raho|रहना rehna rahna|रहता rehta|रहते rehte|होगा hoga|होगी hogi|होंगे honge|होता hota|होती hoti|होते hote|होना hona|हुआ hua|हुई hui|हुए hue|
बोल bol|बोलो bolo|बोला bola|बोली boli|बोलना bolna|कह keh kah|कहा kahaa|कहो kaho|कहना kehna|कहते kehte|सुन sun|सुनो suno|सुना suna|बता bata|बताओ batao|बताया bataya|बताना batana|रुको ruko|रुक ruk|चल chal|चलो chalo|चलते chalte|चलता chalta|चलना chalna|चला chala|चली chali|
भाग bhaag bhag|भागो bhaago bhago|मिल mil|मिला mila|मिली mili|मिले mile|मिलेगा milega|मिलते milte|सो so|सोना sona|बैठो baitho|उठो utho|मारो maro maaro|मार maar|मारा mara maara|मर mar|छोड़ो chhodo chodo|छोड़ chhod chod|पकड़ो pakdo|पकड़ pakad|खोलो kholo|खोल khol|खुला khula|बंद band|
चाहिए chahiye|चाहता chahta|चाहते chahte|सकता sakta|सकती sakti|सकते sakte|पाओगे paoge|पाया paya|लग lag|लगा laga|लगी lagi|लगता lagta|लगे lage|पता pata|समझ samajh|समझो samjho|समझा samjha|बना bana|बनाओ banao|बनाते banate|बनाना banana|बनाया banaya|बनेगा banega|
काम kaam|नाम naam|घर ghar|भाई bhai|यार yaar|दोस्त dost|दोस्तों doston dosto|माँ maa|बाप baap|बेटा beta|लोग log|लोगों logon logo|आदमी aadmi|औरत aurat|बच्चे bachche bacche|दुनिया duniya|ज़िंदगी zindagi jindagi|मौत maut|जान jaan|दिल dil|प्यार pyaar pyar|बात baat|बातें baatein|
जगह jagah|रास्ता raasta rasta|दरवाज़ा darwaza|पानी paani pani|खाना khana|पैसा paisa|पैसे paise|आँख aankh|आँखें aankhein|हाथ haath hath|सर sar|सिर sir|साँस saans sans|खून khoon|आवाज़ awaaz awaz aawaz|कदम kadam|नक्शे nakshe|नक्शा naksha|अँधेरा andhera|अँधेरे andhere|बिजली bijli|मिनट minute minat|
अच्छा achha acha accha|अच्छी achhi achi acchi|अच्छे achhe ache acche|सही sahi|ग़लत galat|ठीक theek thik|साफ़ saaf saf|बड़ा bada|बड़ी badi|बड़े bade|छोटा chhota chota|छोटी chhoti choti|नया naya|नई nayi nai|नए naye|पुराना purana|ख़ुश khush|ख़ुद khud|जल्दी jaldi|धीरे dheere dhire|चुप chup|तेज़ tez|
अकेला akela|अकेली akeli|ख़त्म khatam khatm|शुरू shuru|वापस wapas vapas|मुश्किल mushkil|आसान aasan|ज़रूर zaroor jarur|ज़रूरत zaroorat|कमाल kamaal|मज़ा maza|डर dar darr|गुस्सा gussa|नमस्ते namaste|नमस्कार namaskar|धन्यवाद dhanyavaad dhanyawad|शुक्रिया shukriya|
लड़का ladka|लड़की ladki|सड़क sadak|गाड़ी gaadi gadi|पड़ा pada|पड़ेगा padega|पड़ता padta|बढ़ो badho|बढ़ badh|लड़ो lado|लड़ाई ladai|खड़ा khada|खड़े khade|तोड़ tod|तोड़ो todo|जोड़ jod|थक thak|दुश्मन dushman|गोली goli|फ़ौज fauj|सरकार sarkar|देश desh|भारत bharat|शहर shehar shahar|
मकान makaan makan|ज़मीन zameen jameen|कीमत keemat kimat|सपना sapna|सपने sapne|सपनों sapno sapnon|कहानी kahani|वाला wala|वाली wali|वाले wale|कि kee|बिल्कुल bilkul|हमेशा hamesha|उठ uth|उठा utha uthaa|उठी uthi|बज baj|बजे baje|होनी honi|होने hone|अचानक achanak|बारिश barish baarish|मौसम mausam|हवा hawa|दवा dawa|मज़बूत majboot mazboot|कमरा kamra|कमरे kamre|नींव neev|भरोसा bharosa|बंदूक bandook|हमला hamla|ख़तरा khatra|मिशन mission|इतना itna|इतनी itni|इतने itne|उतना utna|दूसरा doosra dusra|दूसरी doosri dusri|तरफ़ taraf|तरह tarah|बारे baare|
"""
HINDI = {roman: word for entry in WORDS.replace("\n", "").split("|") if entry for word, *romans in [entry.split()] for roman in romans}
CONSONANTS = {"chh": "छ", "ksh": "क्ष", "gy": "ज्ञ", "kh": "ख", "gh": "घ", "ch": "च", "jh": "झ", "th": "थ", "dh": "ध", "ph": "फ", "bh": "भ", "sh": "श", "ck": "क",
              "k": "क", "g": "ग", "c": "क", "j": "ज", "t": "त", "d": "द", "n": "न", "p": "प", "f": "फ़", "b": "ब", "m": "म", "y": "य", "r": "र", "l": "ल",
              "v": "व", "w": "व", "s": "स", "h": "ह", "z": "ज़", "q": "क़", "x": "क्स"}
VOWELS = {"aa": ("आ", "ा"), "ai": ("ऐ", "ै"), "au": ("औ", "ौ"), "ee": ("ई", "ी"), "ii": ("ई", "ी"), "oo": ("ऊ", "ू"), "uu": ("ऊ", "ू"), "ei": ("ए", "े"),
          "a": ("अ", ""), "i": ("इ", "ि"), "u": ("उ", "ु"), "e": ("ए", "े"), "o": ("ओ", "ो")}
AT_END = {"a": ("आ", "ा"), "i": ("ई", "ी"), "u": ("ऊ", "ू")}  # a short letter closing a word is long in Hindi
PIECE = re.compile("|".join(sorted([*CONSONANTS, *VOWELS], key=len, reverse=True)))
english: set[str] = set()


def is_english(word: str) -> bool:
    if not english:
        try:
            english.update(w.strip().lower() for w in open("/usr/share/dict/words"))
        except OSError:
            english.add("the")
    return any(w in english for w in (word, re.sub(r"(s|es|ed|d|ing)$", "", word), re.sub(r"(ing|ed)$", "e", word)))


def spell(word: str) -> str:
    """An unknown Hindi word, by its sound."""
    ending = re.search(r"(?<=[a-z]{2})(ein|on)$", word)
    if ending and len(word) > 4:  # plurals: mazdooron, boondein
        return spell(word[:ending.start()]) + {"ein": "ें", "on": "ों"}[ending[0]]
    word = re.sub(r"(?<=[^aeiou])a(?=[^aeiou][ai]$|[nty]e$)", "aa", word)  # suhana, bulaya, kahani
    pieces, out, after = PIECE.findall(word), "", False  # after: the last letter was a consonant
    for i, p in enumerate(pieces):
        last = i == len(pieces) - 1
        if p in VOWELS:
            full, sign = AT_END[p] if last and p in AT_END and i else VOWELS[p]
            out, after = out + (sign if after else full), False
            continue
        if after and p == pieces[i - 1]:
            out += "्"  # a doubled letter
        elif after and (p in "yrv" or len(out) == 1):
            out += "्"
        if p == "n" and not last and i and pieces[i + 1] in CONSONANTS and pieces[i + 1] not in "nyrvwhm":
            out, after = out + "ं", False
            continue
        out, after = out + CONSONANTS[p], True
    return out


def to_devanagari(text: str) -> str:
    """Only sentences that are Hindi change. A name keeps its letters when it is an English word."""
    from engine import is_hindi

    def write(found):
        word = found[0].lower()
        if word in HINDI:
            return HINDI[word]
        return found[0] if found[0].isupper() and len(word) > 1 or is_english(word) else spell(word)

    def hindi(sentence):
        words = re.findall(r"[a-z]+", sentence.lower())
        return is_hindi(sentence) or not all(map(is_english, words)) or len(words) < 3 and all(w in HINDI for w in words)

    if not is_hindi(text):
        return text
    pieces = re.findall(r"[^.!?।\n]+[.!?।\n]*|[.!?।\n]+", text)
    return "".join(re.sub(r"(?<!\[)\b[A-Za-z]+\b(?!\])", write, p) if hindi(p) else p for p in pieces)


# ---- the other way: Hindi letters to English ones ----
FIRST = {}
for _roman, _word in HINDI.items():
    FIRST.setdefault(unicodedata.normalize("NFD", _word), _roman)
SOUNDS = dict(zip("कखगघङचछजझञटठडढणतथदधनपफबभमयरलळवशषसह", "k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l l v sh sh s h".split()))
DOTTED = {"क": "q", "ख": "kh", "ग": "g", "ज": "z", "ड": "d", "ढ": "dh", "फ": "f"}
SIGNS = {"ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "ृ": "ri", "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ॉ": "o", "ॅ": "e"}
ALONE = {"अ": "a", "आ": "aa", "इ": "i", "ई": "i", "उ": "u", "ऊ": "u", "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऑ": "o", "ऍ": "e"}


def sound_out(word: str) -> str:
    """One Hindi word by its sound, without the short a that nobody says."""
    parts = []  # [consonants, vowel, sure of the vowel]
    for c in word:
        if c in SOUNDS:
            parts.append([SOUNDS[c], "a", False])
        elif c == "़" and parts:
            parts[-1][0] = DOTTED.get(next((k for k, v in SOUNDS.items() if v == parts[-1][0]), ""), parts[-1][0])
        elif c in SIGNS and parts:
            parts[-1][1:] = SIGNS[c], True
        elif c == "्" and parts:
            parts[-1][1:] = "", True
        elif c in ALONE:
            parts.append(["", ALONE[c], True])
        elif c in "ंँ" and parts:
            parts[-1][1] += "n"
        elif c == "ः" and parts:
            parts[-1][1] += "h"
    for i in range(len(parts) - 1, 0, -1):
        if parts[i][2] or parts[i][1] != "a":
            continue
        last = i == len(parts) - 1
        if last and parts[i - 1][1] or not last and parts[i - 1][1] and parts[i + 1][1]:
            parts[i][1] = ""  # घर ghar, करना karna
    return "".join(a + b for a, b, _ in parts)


def to_roman(text: str) -> str:
    """Hindi in English letters, word for word."""
    def write(found):
        word = unicodedata.normalize("NFD", found[0])
        return FIRST.get(word) or sound_out(word)

    out = re.sub(r"[\u0900-\u0963\u0970-\u097f]+", write, text.replace("।", "."))
    return out.translate({0x966 + i: str(i) for i in range(10)})


def alike(sounded: str, spelled: str) -> bool:
    """Whether two spellings can be the same word: they share most of their consonant sounds."""
    def bones(w):
        w = re.sub(r"[^a-z]", "", w.lower())
        for a, b in (("tion", "shn"), ("ph", "f"), ("ck", "k"), ("sh", "s"), ("ch", "c"), ("x", "ks"), ("q", "k"), ("w", "v"), ("z", "j"), ("g", "j"), ("c", "k")):
            w = w.replace(a, b)
        return re.sub(r"(.)\1+", r"\1", re.sub(r"[aeiouyh]", "", w))

    a, b = bones(sounded), bones(spelled)
    if not a or not b:
        return True
    from difflib import SequenceMatcher
    return SequenceMatcher(None, a, b).ratio() >= .45
