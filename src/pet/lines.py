import random

LINES = {
    "greet_morning": ["Good morning!", "Rise and shine!", "Morning! Ready for today?"],
    "greet_afternoon": ["Hi hi! Good afternoon!", "Back at it?", "Afternoon! Snack time?"],
    "greet_evening": ["Good evening!", "Evening! How was your day?", "Hello again!"],
    "back": ["Welcome back!", "You're back! I missed you.", "Yay, you're here!"],
    "battery": ["Battery is low! Plug in soon.", "Your battery needs a snack!"],
    "focus_start": ["Focus time! I'll be quiet.", "You've got this. I'm right here."],
    "focus_done": ["Time's up! Great focus!", "Nice work! Stretch break?"],
    "greet_night": ["It's late... you're up too?", "Night owl mode!", "Shhh, it's so quiet tonight."],
    "affection": ["I'm really glad you're my buddy.", "Best desktop ever: yours.",
                  "Thanks for keeping me company <3"],
    "missed": ["I missed you!", "You're back! It felt long.", "Welcome back! I waited."],
    "wake": ["Mmm... good morning!", "I'm up, I'm up!", "That was a nice nap."],
    "sleepy": ["So sleepy... zzz", "Nap time...", "*yawn* five minutes..."],
    "grumpy": ["Hey! I was sleeping!", "Five more minutes...", "Whoa! Too early!"],
    "pet": ["Hehe, that tickles!", "I love head pats!", "More! More!", "<3"],
    "click": ["Hi!", "Boop!", "Yes?", "Hehe!"],
    "grab": ["Eep! Put me down!", "Whoa, I'm flying!", "Hey, my head!"],
    "fall": ["Wheee!", "Aaah!", "Oof! Landed it."],
    "scare": ["Whoa! Slow down!", "Eek! So fast!", "You startled me!"],
    "near": ["Hi there!", "Oh, you're close!", "Want to play?"],
    "follow": ["Wait for me!", "Coming!", "Hey, where are you going?"],
    "bored": ["I'm bored... play with me?", "Psst... click me!", "Hmm, so quiet..."],
    "idle_morning": ["Coffee time?", "Today's going to be good.", "Drink some water!"],
    "idle_afternoon": ["Stretch your back!", "You're doing great.", "Snack break?"],
    "idle_evening": ["Almost done for today?", "Look at all that work!", "Cozy evening."],
    "idle_night": ["Don't stay up too late.", "Zzz... almost.", "Quiet night."],
    "break": ["Break time! Stretch and look away.", "Rest your eyes for a bit!",
              "Time to stand up and stretch!"],
    "late": ["It's getting late. Sleep soon?", "Even I'm sleepy now.", "Your bed misses you."],
}

def pick(kind):
    return random.choice(LINES.get(kind, ["..."]))