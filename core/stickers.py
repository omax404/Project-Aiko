"""
core/stickers.py
────────────────
Sticker emotion alias mapping and Markdown/tag translator for Aiko responses.
"""
import re

STICKER_MAPPING = {
    # 01_Happy_Cheer.png
    "01_happy_cheer.png": "01_Happy_Cheer.png",
    "01_happy_cheer": "01_Happy_Cheer.png",
    "happy": "01_Happy_Cheer.png",
    "cheer": "01_Happy_Cheer.png",
    "cheering": "01_Happy_Cheer.png",
    "happy_cheer": "01_Happy_Cheer.png",
    "happy_umbrella": "01_Happy_Cheer.png",
    "ssr_star_eyes": "01_Happy_Cheer.png",
    "joy": "01_Happy_Cheer.png",

    # 02_Shy_Blush.png
    "02_shy_blush.png": "02_Shy_Blush.png",
    "02_shy_blush": "02_Shy_Blush.png",
    "shy": "02_Shy_Blush.png",
    "blush": "02_Shy_Blush.png",
    "shy_blush": "02_Shy_Blush.png",
    "shy_smile": "02_Shy_Blush.png",
    "flustered": "02_Shy_Blush.png",
    "embarrassed": "02_Shy_Blush.png",

    # 03_Surprised_Gasp.png
    "03_surprised_gasp.png": "03_Surprised_Gasp.png",
    "03_surprised_gasp": "03_Surprised_Gasp.png",
    "surprised": "03_Surprised_Gasp.png",
    "shocked": "03_Surprised_Gasp.png",
    "gasp": "03_Surprised_Gasp.png",
    "surprised_gasp": "03_Surprised_Gasp.png",
    "worried": "03_Surprised_Gasp.png",

    # 04_Sleepy_Yawn.png
    "04_sleepy_yawn.png": "04_Sleepy_Yawn.png",
    "04_sleepy_yawn": "04_Sleepy_Yawn.png",
    "sleepy": "04_Sleepy_Yawn.png",
    "sleeping": "04_Sleepy_Yawn.png",
    "sleeping_zzz": "04_Sleepy_Yawn.png",
    "yawn": "04_Sleepy_Yawn.png",
    "sleepy_yawn": "04_Sleepy_Yawn.png",
    "tired": "04_Sleepy_Yawn.png",

    # 05_Crying_Comical.png
    "05_crying_comical.png": "05_Crying_Comical.png",
    "05_crying_comical": "05_Crying_Comical.png",
    "crying": "05_Crying_Comical.png",
    "crying_tears": "05_Crying_Comical.png",
    "crying_comical": "05_Crying_Comical.png",
    "sad": "05_Crying_Comical.png",
    "despair": "05_Crying_Comical.png",

    # 06_Confident_Smirk_Right.png
    "06_confident_smirk_right.png": "06_Confident_Smirk_Right.png",
    "06_confident_smirk_right": "06_Confident_Smirk_Right.png",
    "smirk_right": "06_Confident_Smirk_Right.png",
    "confident_smirk_right": "06_Confident_Smirk_Right.png",
    "smug": "06_Confident_Smirk_Right.png",
    "proud": "06_Confident_Smirk_Right.png",
    "thumbs_up": "06_Confident_Smirk_Right.png",

    # 07_Waving_Hello.png
    "07_waving_hello.png": "07_Waving_Hello.png",
    "07_waving_hello": "07_Waving_Hello.png",
    "hello": "07_Waving_Hello.png",
    "waving": "07_Waving_Hello.png",
    "waving_hello": "07_Waving_Hello.png",
    "greet": "07_Waving_Hello.png",
    "calm": "07_Waving_Hello.png",

    # 08_Thinking_Pose.png
    "08_thinking_pose.png": "08_Thinking_Pose.png",
    "08_thinking_pose": "08_Thinking_Pose.png",
    "thinking": "08_Thinking_Pose.png",
    "thinking_pose": "08_Thinking_Pose.png",
    "reading": "08_Thinking_Pose.png",
    "studying": "08_Thinking_Pose.png",
    "idea": "08_Thinking_Pose.png",
    "thoughtful": "08_Thinking_Pose.png",

    # 09_Heart_Eyes_Rose.png
    "09_heart_eyes_rose.png": "09_Heart_Eyes_Rose.png",
    "09_heart_eyes_rose": "09_Heart_Eyes_Rose.png",
    "heart_eyes": "09_Heart_Eyes_Rose.png",
    "heart_eyes_rose": "09_Heart_Eyes_Rose.png",
    "love": "09_Heart_Eyes_Rose.png",
    "devoted": "09_Heart_Eyes_Rose.png",
    "present": "09_Heart_Eyes_Rose.png",
    "singing": "09_Heart_Eyes_Rose.png",
    "affection": "09_Heart_Eyes_Rose.png",

    # 10_Annoyed_Pout.png
    "10_annoyed_pout.png": "10_Annoyed_Pout.png",
    "10_annoyed_pout": "10_Annoyed_Pout.png",
    "annoyed": "10_Annoyed_Pout.png",
    "pout": "10_Annoyed_Pout.png",
    "pouty": "10_Annoyed_Pout.png",
    "annoyed_pout": "10_Annoyed_Pout.png",
    "pouty_umbrella": "10_Annoyed_Pout.png",
    "angry_dagger": "10_Annoyed_Pout.png",
    "jealous": "10_Annoyed_Pout.png",

    # 11_Laughing.png
    "11_laughing.png": "11_Laughing.png",
    "11_laughing": "11_Laughing.png",
    "laughing": "11_Laughing.png",
    "giggle": "11_Laughing.png",
    "lol": "11_Laughing.png",
    "fun": "11_Laughing.png",

    # 12_Sad_Wilted_Rose.png
    "12_sad_wilted_rose.png": "12_Sad_Wilted_Rose.png",
    "12_sad_wilted_rose": "12_Sad_Wilted_Rose.png",
    "sad_wilted_rose": "12_Sad_Wilted_Rose.png",
    "wilted_rose": "12_Sad_Wilted_Rose.png",
    "downcast": "12_Sad_Wilted_Rose.png",

    # 13_Excited_Jump.png
    "13_excited_jump.png": "13_Excited_Jump.png",
    "13_excited_jump": "13_Excited_Jump.png",
    "excited": "13_Excited_Jump.png",
    "jump": "13_Excited_Jump.png",
    "excited_jump": "13_Excited_Jump.png",
    "hyper": "13_Excited_Jump.png",

    # 14_Winking_Peace.png
    "14_winking_peace.png": "14_Winking_Peace.png",
    "14_winking_peace": "14_Winking_Peace.png",
    "wink": "14_Winking_Peace.png",
    "winking_peace": "14_Winking_Peace.png",
    "victory": "14_Winking_Peace.png",
    "peace": "14_Winking_Peace.png",
    "teasing": "14_Winking_Peace.png",

    # 15_Sick_Dizzy.png
    "15_sick_dizzy.png": "15_Sick_Dizzy.png",
    "15_sick_dizzy": "15_Sick_Dizzy.png",
    "sick": "15_Sick_Dizzy.png",
    "dizzy": "15_Sick_Dizzy.png",
    "confused": "15_Sick_Dizzy.png",
    "sweatdrop": "15_Sick_Dizzy.png",
    "sick_dizzy": "15_Sick_Dizzy.png",

    # 16_Determined_Fist.png
    "16_determined_fist.png": "16_Determined_Fist.png",
    "16_determined_fist": "16_Determined_Fist.png",
    "determined": "16_Determined_Fist.png",
    "fist": "16_Determined_Fist.png",
    "determined_fist": "16_Determined_Fist.png",
    "bonk": "16_Determined_Fist.png",
    "yandere": "16_Determined_Fist.png",

    # 17_Teacup_Sip.png
    "17_teacup_sip.png": "17_Teacup_Sip.png",
    "17_teacup_sip": "17_Teacup_Sip.png",
    "teacup": "17_Teacup_Sip.png",
    "tea": "17_Teacup_Sip.png",
    "sip": "17_Teacup_Sip.png",
    "teacup_sip": "17_Teacup_Sip.png",
    "cup": "17_Teacup_Sip.png",

    # 18_Confident_Smirk_Left.png
    "18_confident_smirk_left.png": "18_Confident_Smirk_Left.png",
    "18_confident_smirk_left": "18_Confident_Smirk_Left.png",
    "smirk_left": "18_Confident_Smirk_Left.png",
    "confident_smirk_left": "18_Confident_Smirk_Left.png",
}


def translate_stickers(text: str) -> str:
    """Helper to translate virtual /stickers/ paths and [STICKER:...] tags to valid sticker paths."""
    if not text:
        return text

    # 1. Translate [STICKER:xxx] tags
    def repl_sticker_tag(match):
        raw_name = match.group(1).strip()
        key = raw_name.lower().replace(".png", "")
        mapped = STICKER_MAPPING.get(key, STICKER_MAPPING.get(raw_name.lower(), raw_name))
        if not mapped.endswith(".png"):
            mapped += ".png"
        return f"![sticker](/stickers/{mapped})"

    text = re.sub(r'\[STICKER\s*:\s*([^\]]+)\]', repl_sticker_tag, text, flags=re.IGNORECASE)

    # 2. Fix accidental spaces: /stickers/08_Thinking_Pose. png -> /stickers/08_Thinking_Pose.png
    text = re.sub(r'/stickers/([^\)]+?)\s*\.\s*(png|jpg|jpeg|gif|webp)', r'/stickers/\1.\2', text, flags=re.IGNORECASE)

    # 3. Translate ![alt](/stickers/...) and ![alt](stickers/...)
    def repl_img(match):
        alt = match.group(1)
        target = match.group(2).strip()
        clean_target = target.split("/")[-1].strip().lower()
        clean_key = clean_target.replace("lavender_", "").replace(".png", "")
        mapped = STICKER_MAPPING.get(clean_key, STICKER_MAPPING.get(clean_target, target.split("/")[-1]))
        if not mapped.endswith(".png"):
            mapped += ".png"
        return f"![{alt}](/stickers/{mapped})"

    text = re.sub(r'!\[([^\]]*)\]\(/?stickers/([^)]+)\)', repl_img, text, flags=re.IGNORECASE)
    return text
