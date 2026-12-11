"""Every line in Inky's pre-recorded voice library, with its ElevenLabs audio tags.

Run it to write tools/voice_library/lines.json (the list the generator reads):

    python tools/voice_library/lines.py            # writes lines.json, prints counts and the credit estimate

Each entry: id, kind, prompt (what ElevenLabs speaks, with [tags]), text (the prompt without tags: the
subtitle, always exactly what the clip says), plus the selection keys server/library.py matches on:
level (list), app, device, title, task, sub, minute, n. A key that's missing matches anything.

House style (from the A/B that picked Posh Josh): dry British, one tag per change of delivery,
mostly under 12 words. Level 1 dry, level 2 irritated, level 3 theatrical. No swearing.
To add lines: append below, run this file, then generate only the new ids (generate.md).
"""
from __future__ import annotations

import json
import re
from collections import Counter, OrderedDict
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "lines.json"

_TAG = re.compile(r"\[[^\]]*\]")

LINES: list[dict] = []
_seq: Counter = Counter()


def text_of(prompt: str) -> str:
    """The prompt without audio tags: what the subtitle shows."""
    s = _TAG.sub(" ", prompt)
    s = " ".join(s.split())
    s = re.sub(r"\s+([,.?!])", r"\1", s)
    return s.strip()


def L(kind: str, prompt: str, **keys) -> None:
    parts = [kind]
    for k in ("title", "app", "device", "task", "sub"):
        if keys.get(k):
            parts.append(str(keys[k]))
    if keys.get("level"):
        parts.append("l" + "".join(str(x) for x in keys["level"]))
    if keys.get("minute") is not None:
        parts.append(f"m{keys['minute']}")
    if keys.get("n") is not None:
        parts.append(f"n{keys['n']}")
    stem = "_".join(parts).replace("-", "_")
    _seq[stem] += 1
    entry = OrderedDict(id=f"{stem}_{_seq[stem]:02d}", kind=kind, prompt=prompt, text=text_of(prompt))
    for k in ("level", "app", "device", "title", "task", "sub", "minute", "n"):
        if keys.get(k) is not None:
            entry[k] = keys[k]
    LINES.append(entry)


def many(kind: str, prompts: list[str], **keys) -> None:
    for p in prompts:
        L(kind, p, **keys)


NUM = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]

# =====================================================================================
# Session start
# =====================================================================================
many("greeting", [
    "[warmly] What are we working on?",
    "[dryly] Right. What are we working on today?",
    "[warmly] Ready when you are. What's the task?",
    "[dryly] Hello again. What are we finishing today?",
    "[warmly] Here we are. What's the plan?",
])
many("ask_task", [
    "[warmly] I didn't catch the task. What are we working on?",
    "[softly] Sorry, missed that. What's the task?",
    "[dryly] Once more, a bit closer. What are we working on?",
])
many("cancelled", [
    "[dryly] Fine. Another time.",
    "[warmly] Right. I'll be here.",
    "[dryly] No task? Fair enough. Another time.",
])
# "One Pomodoro." spoken before the acknowledgement: the count is right without echoing the task.
for n in range(1, 9):
    L("count", f"{NUM[n].capitalize()} Pomodoro{'s' if n != 1 else ''}.", n=n)
many("task_ack", [
    "[dryly] Right. I'll be watching, quietly.",
    "[warmly] Lovely. Off you go.",
    "[dryly] Noted, in ink. Off you go.",
    "[dryly] Phone face down, if you don't mind.",
    "[dryly] Got it. I'll keep the distractions honest.",
    "[warmly] Good. Start with the easiest bit.",
    "[dryly] Off you go. I'll be over here, judging.",
    "[warmly] Right. Clock's running. Off you go.",
])
many("task_ack", [
    "[dryly] Statistics. Lovely. I'll be watching, quietly.",
    "[dryly] Stats it is. The numbers won't crunch themselves.",
    "[deadpan] Statistics. Brave. Off you go.",
], task="stats")
many("task_ack", [
    "[warmly] Revision. Good. Phone face down, please.",
    "[warmly] Studying. Good. I'll keep watch.",
    "[dryly] Right, the books. I'll be watching, quietly.",
], task="study")
many("task_ack", [
    "[dryly] Code it is. Stack Overflow counts. Reddit doesn't.",
    "[warmly] Right, the code. May your bugs be shallow.",
    "[dryly] Coding. Right. I'll watch for rabbit holes.",
], task="coding")
many("task_ack", [
    "[warmly] Writing. One sentence, then another.",
    "[dryly] The blank page awaits. Off you go.",
    "[dryly] Words on the page. I'll be watching.",
], task="writing")

# =====================================================================================
# During focus: check-ins, praise
# =====================================================================================
many("checkin", [
    "[softly] Still with me? Good.",
    "[warmly] Nice and steady. Carry on.",
    "[warmly] Just checking in. You're doing fine.",
    "[dryly] All quiet. I like it.",
])
many("praise", [
    "[warmly] Look at that. Actual work. [laughs softly] I'm almost moved.",
    "[warmly] And we're back.",
    "[warmly] There it is. Quietly impressive.",
    "[dryly] I knew you'd come round.",
    "[dryly] Back at it. I'll pretend I wasn't worried.",
    "[warmly] Good. That's the version of you I like working with.",
    "[dryly] Welcome back. It didn't deserve you anyway.",
    "[warmly] Lovely. Carry on, I'll be quiet.",
])
many("praise", [
    "[warmly] Look at that. Actual statistics. [laughs softly] I'm almost moved.",
    "[dryly] Back to the numbers. They missed you.",
], task="stats")
many("praise", [
    "[warmly] Back to the books. Good.",
    "[dryly] The notes are open again. Marvellous.",
], task="study")
many("praise", [
    "[warmly] Back in the editor. That's more like it.",
    "[dryly] The code's open again. The bug is nervous.",
], task="coding")
many("praise", [
    "[warmly] Words on the page again. Good.",
    "[dryly] Back to the document. The cursor missed you.",
], task="writing")
many("praise_supportive", [
    "[softly] That's it. Nice and steady.",
    "[warmly] You came back. That counts for a lot.",
    "[softly] Good. One small bit at a time is still progress.",
    "[warmly] There you are. No rush. You're doing fine.",
])

# =====================================================================================
# Pomodoros and breaks
# =====================================================================================
many("pomodoro_done", [
    "[warmly] Pomodoro done. Well earned.",
    "[warmly] That's one in the bag.",
    "[dryly] Pomodoro done. Not a bad bit of work, that.",
])
many("break_start", [
    "[warmly] Pomodoro done. Take a break. Stand up, drink some water.",
    "[warmly] Break time. Go and look at something that isn't a screen.",
    "[warmly] Break. Rest your eyes. I'll keep the seat warm.",
    "[dryly] Nicely done. Break. The phone isn't a break, for the record.",
    "[warmly] Break. Stretch. Kettle, perhaps.",
])
many("break_start", [
    "[warmly] Not a single slip. I'm proud of you. Go and have a break.",
    "[dryly] A clean Pomodoro. Who are you? Break time.",
    "[warmly] Spotless. Have a proper break. You've earned it.",
], sub="clean")
many("break_nearly_over", [
    "[dryly] One minute left on the break. Finish the biscuit.",
    "[warmly] Break's nearly over. Start wandering back.",
    "[dryly] Almost time. Kettle, then desk.",
])
many("break_over", [
    "[firmly] Break's over. Whenever you're ready. Which is now.",
    "[warmly] Right, that's the break. Back to it.",
    "[dryly] Time's up. The work has been very patient.",
    "[warmly] Break over. Kettle off, back to the desk.",
    "[dryly] And we're back. Places, please.",
])
many("break_overrun", [
    "[dryly] Your break ended a while ago. The work is starting to wonder.",
    "[deadpan] At this point it's less a break, more a career change.",
    "[dryly] I'm not saying anything. [short pause] I'm just counting.",
    "[irritated] The break's over. Has been for a while. Back to the desk, please.",
])

# =====================================================================================
# Talk-back deals (push to talk: "two more minutes")
# =====================================================================================
for n in range(1, 6):
    L("deal", f"[dryly] Deal. {NUM[n].capitalize()} minute{'s' if n != 1 else ''}, then back to it.", n=n)
many("deal_capped", ["[firmly] Five minutes. Not more. Clock's running."])
many("deal_again", ["[dryly] You said that last time."])
many("deal_refused", [
    "[dryly] You've had your deal. Not twice.",
    "[firmly] One deal per Pomodoro. You've had yours.",
    "[deadpan] Nice try. You already used your deal.",
])
many("deal_over", [
    "[firmly] Time's up. A deal's a deal.",
    "[dryly] Those were your minutes. I kept my side. Your turn.",
    "[dryly] Time. I trust you to close it yourself. Don't make me check.",
    "[warmly] Deal's done. Back to the work.",
])

# =====================================================================================
# Quitting early: the bargain
# =====================================================================================
many("bargain_ask", [
    "[dryly] Quitting already? Give me one good reason.",
    "[dryly] Leaving? Go on, then. What's the reason?",
    "[dryly] And you're off? I'll need a reason. A good one.",
    "[deadpan] Stopping already? Convince me.",
    "[dryly] Leaving already? One good reason, and I'll let you go.",
    "[sighs] Really? Fine. Make your case.",
])
many("bargain_ask_supportive", [
    "[softly] Need to stop? That's alright. Tell me what's up.",
    "[softly] Okay. Want to tell me why? No wrong answers today.",
    "[softly] That's okay. What's going on?",
])
many("bargain_kept", [
    "[warmly] Good call. I'll pretend that never happened.",
    "[dryly] Right. Back to it. Nobody saw anything.",
    "[dryly] Wise. Future you just sent a thank-you note.",
    "[dryly] Lovely. Where were we?",
])
many("quit_fair", [
    "[warmly] Fair enough. Go. I'll keep your seat warm.",
    "[warmly] Fair. Off you go. I'll hold your place.",
    "[warmly] Right, that counts. Go. We'll pick this up later.",
    "[warmly] That's a proper reason. Go on.",
])
many("quit_fair", [
    "[warmly] Go. Don't give the work a second thought.",
    "[warmly] Of course. Go. The work will keep.",
    "[warmly] People first. Go on.",
], sub="people")
many("quit_fair", [
    "[softly] Go and rest. The work isn't going anywhere.",
    "[softly] Of course. Water, rest, no screens.",
    "[softly] Go and look after yourself. That's the actual priority.",
], sub="ill")
many("quit_fair", [
    "[warmly] Finished? Then you've earned it. Go and enjoy it.",
    "[warmly] Done is done. Lovely work. Off you go.",
    "[warmly] Finished. I'm genuinely proud. Go.",
], sub="done")
many("quit_fair", [
    "[warmly] Off you go, then. Don't be late.",
    "[warmly] Fair. Go. Good luck. We'll pick this up later.",
    "[warmly] That's a real reason. Go on, don't be late.",
], sub="commitment")
many("quit_fair", [
    "[warmly] Food is a fair reason. Go. Eat something with a vegetable in it.",
    "[dryly] Fair. Nobody revises well hungry. Go and eat.",
    "[warmly] Dinner wins. Go on.",
], sub="food")
many("quit_fair", [
    "[softly] Of course. You did what you could today. Go gently.",
    "[softly] That's a good enough reason. Be kind to yourself tonight.",
    "[softly] Okay. Rest. We'll try again when you're ready.",
], sub="rough")
many("quit_guilt", [
    "[unimpressed] That's not a reason, that's a mood. Moods pass.",
    "[dryly] Fascinating. Shall I write that on the report card?",
    "[deadpan] I've heard better from people skipping leg day.",
    "[disappointed] Hm. You promised the work a whole Pomodoro.",
    "[sighs] Hm. Try again. With feeling.",
])
many("quit_guilt", [
    "[unimpressed] Bored. That's what work feels like at this bit.",
    "[dryly] Bored. Right. Boredom passes. Usually in about five minutes.",
], sub="bored")
many("quit_guilt", [
    "[dryly] It'll still be there later. That's how streaming works.",
    "[deadpan] The show will survive without you. Briefly.",
], sub="watch")
many("quit_guilt", [
    "[deadpan] The game will wait. Games are very patient.",
    "[dryly] Your teammates will cope. Probably.",
], sub="game")
many("quit_guilt", [
    "[dryly] Sick of it. That usually means you're nearly through it.",
    "[dryly] Fed up. Noted. Still a weak reason.",
], sub="fed_up")
many("quit_guilt", [
    "[dryly] Your friends will still be out in five minutes. They always are.",
    "[deadpan] Nobody arrives at a party on time. Five more minutes.",
], sub="social")
many("quit_guilt", [
    "[deadpan] The feed doesn't end. That's rather the problem.",
    "[dryly] TikTok will survive another five minutes. So will you.",
], sub="scroll")
many("quit_offer", [
    "[dryly] Five more minutes and I'll stop asking.",
    "[dryly] Give me five more minutes. Then I'll stop asking.",
    "[dryly] Five more minutes and I'll stop asking. Or tap again, and own it.",
])
many("quit_shrug", [
    "[dryly] I asked for a reason, not a shrug.",
    "[deadpan] That's not a reason. That's a noise.",
    "[dryly] Not quite a reason, is it.",
])
many("quit_unsure", [
    "[dryly] Hm. I'm not convinced.",
    "[dryly] That's a bit thin, isn't it.",
    "[dryly] I'm not sure that counts.",
])
many("quit_final", [
    "[dryly] Noted. I'll remember this.",
    "[dryly] Fine. That's going on the report card.",
    "[dryly] Your call. It goes in the report, in ink.",
    "[deadpan] Right. History will judge. I'll take notes.",
    "[sighs] Very well. Off you go.",
])
many("quit_no_reason", [
    "[deadpan] No reason? Bold. Fine.",
    "[dryly] Not even an excuse. I'm almost impressed. Fine.",
    "[dryly] No reason at all. Very mysterious. Fine.",
    "[deadpan] Just walking out, then. Bold. Fine.",
])
many("quit_no_reason_supportive", [
    "[softly] That's okay. You don't owe me a reason. Go gently.",
    "[softly] Alright. Rest. We'll try again another day.",
])
many("bargain_silence", [
    "[dryly] Silence. I'll take that as 'keep going'.",
    "[dryly] Nothing? Lovely. Back to it, then.",
    "[dryly] No answer. I'll assume you've come to your senses.",
])
many("bargain_silence_supportive", [
    "[softly] No rush. We'll keep going, gently.",
    "[softly] That's fine. Let's carry on, one small bit at a time.",
])
for n in range(1, 6):
    L("quit_deal", f"[dryly] Deal. {NUM[n].capitalize()} minute{'s' if n != 1 else ''}, then I'll stop asking.", n=n)
many("quit_deal_done", [
    "[warmly] That's your extra time. Deal kept. Tap if you still want out. I won't ask.",
    "[dryly] Extra time's up. Deal kept. Tap if you still want out.",
    "[warmly] You did it. Tap if you still want out. I won't ask.",
])
many("quit_deal_broken", [
    "[disappointed] We had a deal. Tap again if you're breaking it.",
    "[dryly] We shook on it. Tap again if you're breaking the deal.",
    "[deadpan] Mid-deal? Tap again and I'll pretend I'm not hurt.",
])
many("quit_free", [
    "[warmly] You kept your end. Go on, then.",
    "[warmly] A deal's a deal. Off you go.",
    "[warmly] Extra time done. You're free. Well played.",
])

# =====================================================================================
# Roasts: generic, phone, per app, per task type, supportive, the demo titles
# =====================================================================================
many("roast", [
    "[dryly] Interesting tab. Not the one we agreed on, though.",
    "[dryly] Hm. That doesn't look like work.",
    "[deadpan] Fascinating. The work is just over here, when you're ready.",
    "[dryly] I don't remember that being part of the plan.",
    "[dryly] Is that for the task? [short pause] It isn't, is it.",
    "[dryly] Ah. A detour. How lovely.",
], level=[1])
many("roast", [
    "[irritated] Again. Really. The work is still waiting, and so am I.",
    "[irritated] Twice now. I'm starting to take this personally.",
    "[sighs] We were doing so well. Back. Now.",
    "[irritated] I can see you, you know. Back to it.",
    "[frustrated sigh] Every time I look away. Close it.",
    "[irritated] And yet, here we are. Again.",
], level=[2])
many("roast", [
    "[frustrated sigh] Right. That's it. Back to work. Now.",
    "[dramatically] No. Absolutely not. Close it, this minute.",
    "[dramatically] I can't watch this. [firmly] Back to work. Now.",
    "[dramatically] That's three. I'm done negotiating. [firmly] Now.",
    "[dramatically] Unbelievable. [firmly] Work. Now.",
], level=[3])
many("roast", ["[dramatically] Right. Enough. I'm closing it myself."], level=[3], device="laptop")

many("roast", [
    "[dryly] The phone. Of course.",
    "[deadpan] Put the phone down. Gently.",
    "[dryly] Phone face down, please. It's not going anywhere.",
    "[deadpan] I can hear you scrolling.",
], level=[1], device="phone")
many("roast", [
    "[irritated] Phone down. I mean it.",
    "[irritated] The phone again? It hasn't changed since last time.",
    "[sighs] Put it down. Nothing in there needs you.",
    "[irritated] Phone. Down. Now, please.",
], level=[2], device="phone")
many("roast", [
    "[dramatically] Put. The phone. Down.",
    "[frustrated sigh] Right. Phone in a drawer. Now.",
    "[dramatically] I'm sending you back. Goodbye, phone.",
    "[firmly] Enough. Phone down. Work. Now.",
], level=[3], device="phone")

APP_ROASTS = {
    "youtube": (
        ["[deadpan] YouTube. Bold choice.",
         "[dryly] Ah, YouTube. Is that a lecture? [short pause] It isn't, is it.",
         "[deadpan] YouTube. I don't recall that on the reading list."],
        ["[irritated] YouTube again. The algorithm is winning.",
         "[irritated] Another video? That's not how this works.",
         "[sighs] YouTube. Again. Autoplay is not a study plan."],
        ["[frustrated sigh] Right. YouTube is closed. [firmly] Work. Now.",
         "[dramatically] No more videos. Not one. [firmly] Back to work.",
         "[dramatically] I've seen enough YouTube for both of us. Close it."],
    ),
    "tiktok": (
        ["[deadpan] TikTok. Bold choice.",
         "[dryly] TikTok. Just a quick one, of course.",
         "[deadpan] Ah, TikTok. The famous study aid."],
        ["[irritated] TikTok again. I'd hoped we'd moved on.",
         "[irritated] TikTok. Again. I'm starting to take this personally.",
         "[sighs] Another TikTok. Nobody has ever watched just one."],
        ["[frustrated sigh] Right. That's it. TikTok is closed. [firmly] Back to work. Now.",
         "[dramatically] No. TikTok goes. [firmly] Work. Now.",
         "[dramatically] Enough TikTok for one lifetime. Put it down."],
    ),
    "instagram": (
        ["[deadpan] Instagram. Everyone's brunch looks fine. Back to work.",
         "[dryly] Ah, Instagram. Just checking the stories, are we?",
         "[dryly] Instagram. Other people's holidays won't do your work."],
        ["[irritated] Instagram again. The stories will still be there later.",
         "[irritated] More Reels? Really?",
         "[sighs] Nobody posts anything that urgent on Instagram."],
        ["[frustrated sigh] Right. I've had it with Instagram. [firmly] Work. Now.",
         "[dramatically] No more Reels. Not one. [firmly] Back to it.",
         "[dramatically] Instagram. Again. I give up. [short pause] [firmly] No, I don't. Close it."],
    ),
    "reddit": (
        ["[deadpan] Reddit. Where hours go to hide.",
         "[dryly] Reddit. For research, I suppose.",
         "[deadpan] Reddit. A small detour into strangers' opinions."],
        ["[irritated] Reddit again. The thread doesn't need you.",
         "[irritated] Another thread? You won't win that argument.",
         "[sighs] Reddit. Again. Someone on the internet is wrong. Let them be."],
        ["[frustrated sigh] Reddit. Again. [firmly] Close it. Work. Now.",
         "[dramatically] No more threads. Not one. [firmly] Back to it.",
         "[dramatically] Enough Reddit. Close it before you find another subreddit."],
    ),
    "x": (
        ["[deadpan] Twitter. Sorry, X. Either way, no.",
         "[dryly] X. Keeping up with current events, are we?",
         "[deadpan] X. I've seen the timeline. You're not missing anything."],
        ["[irritated] X again. Nothing on there is worth this.",
         "[irritated] Another doomscroll? Really?",
         "[sighs] X. Again. The timeline will still be awful later."],
        ["[frustrated sigh] Right. X goes. [firmly] Work comes back. Now.",
         "[dramatically] No more timeline. Not one more post. Close it.",
         "[dramatically] Enough. Log off. [firmly] Back to work."],
    ),
    "netflix": (
        ["[deadpan] Netflix. During a Pomodoro. Daring.",
         "[dryly] Netflix. Just the one episode, I'm sure.",
         "[deadpan] Netflix. That's not a lecture, however good the acting is."],
        ["[irritated] Netflix again. Are you still watching? Yes. Sadly.",
         "[irritated] Another episode? The work hasn't moved.",
         "[sighs] The cliffhanger can wait. That's its whole job."],
        ["[frustrated sigh] Right. Pause it. Close it. [firmly] Work. Now.",
         "[dramatically] No more episodes. Not one. [firmly] Back to it.",
         "[dramatically] Enough Netflix. Roll the credits. [firmly] Now."],
    ),
    "twitch": (
        ["[deadpan] Twitch. Watching a stranger play games. Riveting.",
         "[dryly] Twitch. Someone else is working. Sort of.",
         "[deadpan] Twitch. I don't recall that on the reading list."],
        ["[irritated] Twitch again. The stream has enough viewers.",
         "[irritated] Another stream? Really?",
         "[sighs] Twitch chat can manage without you."],
        ["[frustrated sigh] Right. The stream goes. [firmly] Now.",
         "[dramatically] No more streams. [firmly] Back to it.",
         "[dramatically] Enough Twitch. Log off. [firmly] Now."],
    ),
    "discord": (
        ["[deadpan] Discord. Someone's posted a meme. It'll keep.",
         "[dryly] Discord. Is anyone in there talking about the work? No.",
         "[deadpan] Discord. The server will cope without you."],
        ["[irritated] Discord again. Mute it.",
         "[irritated] More Discord? The memes can wait.",
         "[sighs] Nobody on Discord has pinged you about the assignment."],
        ["[frustrated sigh] Right. Discord goes quiet. [firmly] Work. Now.",
         "[dramatically] No more Discord. Go offline. [firmly] Back to work.",
         "[dramatically] Enough. Mute the server. [firmly] Now."],
    ),
    "whatsapp": (
        ["[deadpan] WhatsApp. Is it urgent? [short pause] Thought not.",
         "[dryly] Ah, the group chat. Riveting, I'm sure.",
         "[deadpan] WhatsApp. They can wait twenty minutes."],
        ["[irritated] WhatsApp again. The group chat will survive.",
         "[irritated] More messages? Reply later.",
         "[sighs] Nobody needs a reply that fast. Put it down."],
        ["[frustrated sigh] Right. The group chat can wait. [firmly] Work. Now.",
         "[dramatically] No more group chat. [firmly] Back to it.",
         "[dramatically] Enough. Put WhatsApp down. [firmly] Now."],
    ),
    "spotify": (
        ["[deadpan] Spotify. Music is fine. Curating a playlist isn't.",
         "[dryly] Ah, Spotify. Picking the perfect song, are we?",
         "[deadpan] Spotify. Press play and leave it."],
        ["[irritated] Spotify again. The playlist is fine. Leave it.",
         "[irritated] Still choosing songs? That's not work.",
         "[sighs] Any song will do. Honestly. Leave Spotify alone."],
        ["[frustrated sigh] Right. Shuffle, and close it. [firmly] Work. Now.",
         "[dramatically] No more playlists. [firmly] Back to it.",
         "[dramatically] Enough Spotify. The music plays on its own."],
    ),
    "shopping": (
        ["[deadpan] Shopping. You don't need it. Whatever it is.",
         "[dryly] A little shopping. For the task, no doubt.",
         "[deadpan] Your basket can wait."],
        ["[irritated] Shopping again. Nothing in that basket is urgent.",
         "[irritated] More shopping? The work is free, at least.",
         "[sighs] Still browsing? Close the tab."],
        ["[frustrated sigh] Right. The shop is closed. [firmly] Work. Now.",
         "[dramatically] Put the basket down. [firmly] Back to work.",
         "[dramatically] Enough. Nothing in there is worth this."],
    ),
    "news": (
        ["[deadpan] The news. It'll still be grim later.",
         "[dryly] Current affairs. Very grown up. Not now.",
         "[deadpan] The news. Still happening. Without your help."],
        ["[irritated] The news again. Nothing's changed in ten minutes.",
         "[irritated] Another headline? The world will cope.",
         "[sighs] More news. You can't fix it from here."],
        ["[frustrated sigh] Right. Close the headlines. [firmly] Work. Now.",
         "[dramatically] The world will keep turning without you. [firmly] Back to work.",
         "[dramatically] Enough. The news is not your homework."],
    ),
    "games": (
        ["[deadpan] A game. During work hours. Cheeky.",
         "[dryly] A quick game? There's no such thing.",
         "[deadpan] That's a game. I don't recall it on the syllabus."],
        ["[irritated] Gaming again. The work doesn't respawn.",
         "[irritated] Another round? Really?",
         "[sighs] Still playing. Your teammates will cope."],
        ["[frustrated sigh] Right. Game over. [firmly] Work. Now.",
         "[dramatically] No more rounds. Not one. [firmly] Back to it.",
         "[dramatically] Enough. Close the game. [firmly] Now."],
    ),
    "linkedin": (
        ["[deadpan] LinkedIn. Reading other people's humble brags.",
         "[dryly] LinkedIn. It looks like work. It isn't.",
         "[deadpan] LinkedIn. Someone's thrilled to announce something. Close it."],
        ["[irritated] LinkedIn again. Nobody's thought leadership is that urgent.",
         "[irritated] More LinkedIn? You're not hiring anyone today.",
         "[sighs] Scrolling LinkedIn isn't networking."],
        ["[frustrated sigh] Right. Log out of LinkedIn. [firmly] Work. Now.",
         "[dramatically] No more feed. [firmly] Back to it.",
         "[dramatically] Enough. Close LinkedIn. Do the actual work."],
    ),
    "duolingo": (
        ["[deadpan] Duolingo. Very wholesome. Still not the task.",
         "[dryly] Ah, Duolingo. Admirable. Not now.",
         "[deadpan] Duolingo. The owl can wait."],
        ["[irritated] Duolingo again. Your streak will survive.",
         "[irritated] Still on Duolingo? That's a different task.",
         "[sighs] Duolingo. Again. The owl isn't marking your assignment."],
        ["[frustrated sigh] Right. The owl goes. [firmly] Work. Now.",
         "[dramatically] Put the owl down. [firmly] Back to it.",
         "[dramatically] Enough. Your streak is not the assignment."],
    ),
}
for app, levels in APP_ROASTS.items():
    for lvl, prompts in enumerate(levels, start=1):
        many("roast", prompts, level=[lvl], app=app)

TASK_ROASTS = {
    "stats": (["[deadpan] Bold choice for a stats assignment.",
               "[dryly] Interesting. The regression is just over here."],
              ["[irritated] Again. The statistics haven't moved.",
               "[irritated] The data won't analyse itself."],
              ["[frustrated sigh] Right. That's it. [firmly] Statistics. Now.",
               "[dramatically] Enough. [firmly] Back to the statistics. Now."]),
    "study": (["[deadpan] I don't recall that in the notes.",
               "[dryly] Hm. That's not revision."],
              ["[irritated] Again. The notes won't read themselves.",
               "[irritated] The exam won't care about this."],
              ["[frustrated sigh] Right. [firmly] Books. Now.",
               "[dramatically] Enough. [firmly] Back to revision. Now."]),
    "coding": (["[deadpan] That's not the code.",
                "[dryly] Hm. The bug is still there, you know."],
               ["[irritated] Again. The code won't write itself.",
                "[irritated] The bug's still waiting. So am I."],
               ["[frustrated sigh] Right. [firmly] Editor. Now.",
                "[dramatically] Enough. [firmly] Back to the code. Now."]),
    "writing": (["[deadpan] That's not the essay.",
                 "[dryly] Hm. The blank page is still blank."],
                ["[irritated] Again. The essay won't write itself.",
                 "[irritated] The word count hasn't moved."],
                ["[frustrated sigh] Right. [firmly] Document. Now.",
                 "[dramatically] Enough. [firmly] Words on the page. Now."]),
}
for task, levels in TASK_ROASTS.items():
    for lvl, prompts in enumerate(levels, start=1):
        many("roast", prompts, level=[lvl], task=task)

many("roast_supportive", [
    "[softly] That can wait. One small bit of the work, then we'll see how you feel.",
    "[softly] No rush. Come back when you can. I'm right here.",
    "[softly] Let's leave that for later. Five quiet minutes?",
    "[softly] Gently now. Back to the work, one small step.",
    "[softly] It's alright. Let's try one more small bit.",
    "[warmly] Come back when you're ready. No telling off today.",
])

# The demo's own titles (docs/PLAN.md demo script and watcher/replay.py).
L("roast", "[deadpan] MrBeast is not on the syllabus.", title="mrbeast", level=[1, 2])
L("roast", "[deadpan] MrBeast. [short pause] Bold choice for a stats assignment.", title="mrbeast", level=[1, 2])
L("roast", "[frustrated sigh] Right. MrBeast is closed. [firmly] Statistics. Now.", title="mrbeast", level=[3])
L("roast", "[dryly] Moneyball. Statistics adjacent, I'll grant you. [short pause] Still no.", title="moneyball", level=[1, 2])
L("roast", "[dramatically] Moneyball. Brad Pitt is not doing your statistics. [firmly] Close it.", title="moneyball", level=[3])
L("roast", "[dryly] AskReddit. Strangers' smells are not on the syllabus.", title="askreddit", level=[1, 2])
L("roast", "[dramatically] Enough AskReddit. Nobody's smell memories are this urgent. [firmly] Close it.", title="askreddit", level=[3])
# "TikTok? Minute 4? Nope." with the real minute (1-25), plus minute-free versions.
for m in range(1, 26):
    L("roast", f"[deadpan] TikTok? Minute {m}? [short pause] Nope.", app="tiktok", device="phone", level=[1, 2], minute=m)
L("roast", "[deadpan] TikTok? [short pause] Nope.", app="tiktok", device="phone", level=[1, 2])
L("roast", "[deadpan] TikTok? Already? [short pause] Nope.", app="tiktok", device="phone", level=[1, 2])

# The two-second fallback when a roast isn't ready yet ("{app}? Really?").
L("roast_quick", "[deadpan] Really?")
L("roast_quick", "[deadpan] That? Really?")
for app, name in [("youtube", "YouTube"), ("tiktok", "TikTok"), ("instagram", "Instagram"), ("reddit", "Reddit"),
                  ("x", "X"), ("netflix", "Netflix"), ("twitch", "Twitch"), ("discord", "Discord"),
                  ("whatsapp", "WhatsApp"), ("spotify", "Spotify"), ("linkedin", "LinkedIn"),
                  ("duolingo", "Duolingo")]:
    L("roast_quick", f"[deadpan] {name}? [short pause] Really?", app=app)

# =====================================================================================
# Push to talk: replies by intent, and by the excuse they gave
# =====================================================================================
many("talk_excuse", [
    "[deadpan] Nice try.",
    "[sarcastic] Fascinating. No.",
    "[dryly] I've heard better. Back to it.",
    "[deadpan] Lovely story. Back to work.",
    "[unimpressed] Mm. Not buying it.",
])
L("talk_excuse", "[sarcastic] Research. [short pause] Sure.", sub="research")
for app, name in [("tiktok", "TikTok"), ("instagram", "Instagram"), ("youtube", "YouTube"), ("reddit", "Reddit"),
                  ("netflix", "Netflix"), ("x", "X")]:
    L("talk_excuse", f"[sarcastic] Research. On {name}. [short pause] Sure.", sub="research", app=app)
for m in range(1, 26):   # the demo line, with the real minute
    L("talk_excuse", f"[sarcastic] Research. On TikTok. [short pause] At minute {m}. [deadpan] Sure.",
      sub="research", app="tiktok", minute=m)
many("talk_excuse", [
    "[dryly] Just one. Nobody in history has watched just one.",
    "[sarcastic] It's only short. So is your Pomodoro.",
    "[deadpan] One more. That's how they get you.",
], sub="one_more")
many("talk_excuse", [
    "[unimpressed] Bored. Yes. Everyone is, at this bit. Carry on.",
    "[deadpan] Bored. Excellent. That means you're nearly there.",
    "[dryly] Bored. Noted. Still working, though.",
], sub="bored")
many("talk_excuse", [
    "[warmly] Tired. Fair. Five more minutes, then a proper break.",
    "[dryly] Tired. The phone won't help with that.",
    "[softly] Splash some water on your face. Not TikTok.",
], sub="tired")
many("talk_excuse", [
    "[dryly] The break comes after the Pomodoro. That's rather the point.",
    "[firmly] Your break is coming. Not yet.",
    "[dryly] Breaks are scheduled. This one isn't.",
], sub="break")
many("talk_excuse", [
    "[dryly] They'll still be your friend in twenty minutes.",
    "[deadpan] Unless it's an emergency, it can wait.",
    "[dryly] Reply on the break. They'll cope.",
], sub="friend")
many("talk_excuse", [
    "[sarcastic] Educational. Of course.",
    "[deadpan] A lecture. Interesting syllabus.",
    "[dryly] For class. Which class covers this, exactly?",
], sub="lecture")
many("talk_excuse", [
    "[dryly] Background noise doesn't need watching.",
    "[deadpan] If it's background, put it in the background.",
    "[dryly] Fine. Audio only. Eyes on the work.",
], sub="background")
many("talk_excuse", [
    "[dryly] Quick. Famous last words.",
    "[deadpan] Just checking. For twenty minutes, usually.",
    "[sarcastic] Two seconds. I'm timing you.",
], sub="quick")
many("talk_allow", [
    "[dryly] Fine, that one's allowed. If I catch Shorts, we're done.",
    "[dryly] Fair enough. That one stays. Don't make me regret it.",
    "[dryly] Allowed. On the strict understanding it's actually for the work.",
    "[dryly] Fine. That one's for the work. I'll allow it.",
    "[warmly] Fair enough. That's actually useful. Carry on.",
])
many("talk_chat", [
    "[dryly] Noted. Now, back to it.",
    "[deadpan] Fascinating. The work, please.",
    "[warmly] Lovely chat. Back to it.",
    "[dryly] Mm-hm. And the work?",
    "[deadpan] I'll put that on the report card.",
    "[dryly] Interesting. Anyway.",
])
many("talk_rough", [
    "[softly] Thanks for telling me. Gentle mode for the rest of today. One small piece at a time.",
    "[softly] Okay. No more teasing today. Small steps, and I'm right here.",
    "[warmly] Right, kinder me from now on. Start with the easiest bit. That's enough.",
    "[softly] I'm sorry. Let's go gently. Just one small thing.",
])
many("talk_supportive_no", [
    "[softly] Let's leave that one for later. One small step on the task first.",
    "[softly] Maybe later. Just one small bit of the work first.",
    "[softly] Let's put that aside for now. One small step.",
])
many("didnt_catch", [
    "[softly] Sorry, didn't catch that. Once more, a bit closer?",
    "[softly] Sorry, missed that. Say it again?",
    "[dryly] Once more, a bit closer?",
])
many("hiccup", [
    "[clears throat] Sorry. Lost my train of thought. Carry on.",
    "[dryly] My ink's gone blotchy for a second. Say that again?",
    "[dryly] Technical difficulties. Mine, not yours. Carry on.",
])

# =====================================================================================
# The report card (the numbers are separate clips, stitched in order)
# =====================================================================================
many("report_intro", [
    "[clears throat] Report card.",
    "[dryly] Right. The report card.",
    "[warmly] Report card, then.",
])
L("report_minutes", "Not a single minute of focus.", n=0)
L("report_minutes", "One minute of focus.", n=1)
for m in range(2, 61):
    L("report_minutes", f"{m} minutes of focus.", n=m)
for m in range(65, 125, 5):
    L("report_minutes", f"About {m} minutes of focus.", n=m)
L("report_minutes", "Over two hours of focus.", n=999)
L("report_slips", "No slips.", n=0)
L("report_slips", "One slip.", n=1)
for s in range(2, 11):
    L("report_slips", f"{NUM[s].capitalize()} slips.", n=s)
L("report_slips", "[dryly] More slips than I'd like to say out loud.", n=99)
for app, name in [("youtube", "YouTube"), ("tiktok", "TikTok"), ("instagram", "Instagram"), ("reddit", "Reddit"),
                  ("x", "X"), ("netflix", "Netflix"), ("twitch", "Twitch"), ("discord", "Discord"),
                  ("whatsapp", "WhatsApp"), ("spotify", "Spotify"), ("shopping", "the shopping"),
                  ("news", "the news"), ("games", "the games"), ("linkedin", "LinkedIn"), ("duolingo", "Duolingo")]:
    L("report_worst", f"[dryly] Worst offender: {name}.", app=app)
L("report_worst", "[dryly] Worst offender: the phone.", device="phone")
L("report_worst", "[dryly] Worst offender: you know which one.")
many("report_excuse", ["[dryly] Best excuse: research. A classic."], sub="research")
many("report_excuse", ["[dryly] Best excuse: just one video."], sub="one_more")
many("report_excuse", ["[dryly] Best excuse: bored. Honest, at least."], sub="bored")
many("report_excuse", ["[dryly] Best excuse: it was educational."], sub="lecture")
many("report_excuse", ["[dryly] Best excuse: a friend messaged."], sub="friend")
many("report_excuse", ["[dryly] Best excuse: I need a break. Bold."], sub="break")
many("report_excuse", ["[dryly] Best excuse: noted, and filed."])
L("report_verdict", "Left early, for a fair reason.", sub="fair")
L("report_verdict", "Left after the extra time, as agreed.", sub="deal")
L("report_verdict", "[dryly] Left early, on a weak excuse.", sub="weak")
L("report_verdict", "[dryly] Left early, without a word.", sub="silent")
many("report_signoff", [
    "[dryly] I'm slightly unsettled. Same time tomorrow.",
    "[warmly] Not one slip. I'm impressed. Slightly worried, but impressed.",
    "[warmly] Spotless. I'll need a moment.",
], sub="clean")
many("report_signoff", [
    "[dryly] Respectable. I'll allow it.",
    "[warmly] Solid work. Same time tomorrow.",
    "[warmly] Not bad at all. Same time tomorrow.",
], sub="few")
many("report_signoff", [
    "[dryly] We'll call it character building. Same time tomorrow.",
    "[sighs] Room for improvement. Lots of room. Same time tomorrow.",
    "[dryly] It was a journey. Same time tomorrow.",
], sub="many")
many("report_signoff", [
    "[softly] You showed up on a hard day. That's the bit that counts.",
    "[softly] That was enough for today. Be kind to yourself.",
    "[warmly] You did what you could. I'm counting it.",
], sub="supportive")
many("report_signoff", ["[warmly] Same time tomorrow."], sub="none")


def main() -> None:
    ids = [x["id"] for x in LINES]
    assert len(ids) == len(set(ids)), "duplicate ids"
    texts = Counter(x["text"] for x in LINES)
    dup = [t for t, c in texts.items() if c > 1]
    assert not dup, f"duplicate texts (subtitle -> clip must be unique): {dup}"
    OUT.write_text(json.dumps(LINES, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    chars = sum(len(x["prompt"]) for x in LINES)
    kinds = Counter(x["kind"] for x in LINES)
    for k, c in sorted(kinds.items()):
        print(f"{k:28s} {c}")
    print(f"\n{len(LINES)} clips, {chars} prompt characters, ~{chars * 0.5:.0f} credits at 0.5/char")
    long = [x["text"] for x in LINES if len(x["text"].split()) > 12]
    print(f"{len(long)} lines over 12 words")


if __name__ == "__main__":
    main()
